from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator, validate_ipv46_address
from django.db import models, transaction
from django.db.models import Q
from rest_framework.settings import api_settings

from core.files import storage_name
from core.markdown import render_markdown


class Clearance(models.IntegerChoices):
    L0 = 0, "L0 Public"
    L1 = 1, "L1 Internal"
    L2 = 2, "L2 Restricted"
    L3 = 3, "L3 Compartmented"


class Role(models.TextChoices):
    ENGINEER = "engineer", "Engineer"
    LEAD = "lead", "Project Lead"
    SECURITY_OFFICER = "security_officer", "Security Officer"


class User(AbstractUser):
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.ENGINEER)
    clearance = models.IntegerField(choices=Clearance.choices, default=Clearance.L0)
    bio = models.TextField(max_length=500, blank=True)

    @property
    def is_lead(self):
        return self.role == Role.LEAD

    @property
    def is_security_officer(self):
        return self.role == Role.SECURITY_OFFICER

    @property
    def is_test_login(self):
        """A shared login handed out for testing (settings.TRACKED_ACCOUNTS); its sign-ins are tracked."""
        return self.username in settings.TRACKED_ACCOUNTS

    @property
    def can_view_metrics(self):
        """Stats and the audit log: Security Officers, except shared test logins (they would see who used them)."""
        return self.is_security_officer and not self.is_test_login


class Project(models.Model):
    code = models.CharField(
        max_length=3, unique=True, validators=[RegexValidator(r"^[A-Z]{3}$", "Use three capital letters.")]
    )
    name = models.CharField(max_length=80)
    description = models.TextField(max_length=500, blank=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.name}"


class Team(models.Model):
    class Discipline(models.TextChoices):
        SOFTWARE = "SW", "Software"
        ELECTRICAL = "EE", "Electrical"
        MECHANICAL = "ME", "Mechanical"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="teams")
    discipline = models.CharField(max_length=2, choices=Discipline.choices)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="teams", blank=True)

    class Meta:
        ordering = ["project__code", "discipline"]
        constraints = [models.UniqueConstraint(fields=["project", "discipline"], name="one_team_per_discipline")]

    def __str__(self):
        return self.name

    @property
    def name(self):
        return f"{self.project.code}-{self.discipline}"


class Section(models.Model):
    """A portion of a project. Its teams are the ones whose members may see its documents."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="sections")
    name = models.CharField(max_length=80)
    teams = models.ManyToManyField(Team, related_name="sections", blank=True)

    class Meta:
        ordering = ["project__code", "name"]
        constraints = [models.UniqueConstraint(fields=["project", "name"], name="unique_section_name")]

    def __str__(self):
        return f"{self.project.code} / {self.name}"


class ReadIn(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        ACTIVE = "active", "Active"
        REVOKED = "revoked", "Revoked"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="read_ins")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="read_ins")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REQUESTED)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="read_ins_requested"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="read_ins_approved",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # At most one open (requested or active) read-in per person per project; revoked ones are history.
            models.UniqueConstraint(
                fields=["user", "project"],
                condition=Q(status__in=["requested", "active"]),
                name="one_open_read_in",
            )
        ]

    def __str__(self):
        return f"{self.user} -> {self.project.code} ({self.status})"


class DocType(models.TextChoices):
    SPEC = "SPEC", "Spec"
    ICD = "ICD", "ICD"
    TEST_REPORT = "TR", "Test Report"
    DESIGN_REVIEW = "DR", "Design Review"


class DocStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    REVIEW = "review", "Review"
    RELEASED = "released", "Released"


class DocumentQuerySet(models.QuerySet):
    def visible_to(self, user):
        from core import policy

        return policy.visible_documents(user, self)


class Document(models.Model):
    number = models.CharField(max_length=20, unique=True, editable=False)
    title = models.CharField(max_length=120)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="documents")
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="documents")
    classification = models.IntegerField(choices=Clearance.choices)
    doc_type = models.CharField(max_length=4, choices=DocType.choices)
    status = models.CharField(max_length=10, choices=DocStatus.choices, default=DocStatus.DRAFT)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="documents")
    # Current body, copied from the latest revision so list, search and detail need no join.
    body_md = models.TextField(max_length=50_000)
    body_html = models.TextField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    archived = models.BooleanField(default=False)

    objects = DocumentQuerySet.as_manager()

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return self.number

    def clean(self):
        if self.section_id and self.project_id and self.section.project_id != self.project_id:
            raise ValidationError({"section": "Section belongs to a different project."})

    @staticmethod
    def next_number(project, doc_type):
        prefix = f"{project.code}-{doc_type}-"
        last = (
            Document.objects.filter(number__startswith=prefix).order_by("-number").values_list("number", flat=True)
        ).first()
        seq = int(last.rsplit("-", 1)[1]) + 1 if last else 1
        return f"{prefix}{seq:04d}"

    @transaction.atomic
    def save_revision(self, author, change_note):
        """Save the document and append its current body as a new revision."""
        self.body_html = render_markdown(self.body_md)
        if not self.number:
            self.number = Document.next_number(self.project, self.doc_type)
        self.full_clean()
        self.save()
        last = self.revisions.order_by("-number").values_list("number", flat=True).first() or 0
        return Revision.objects.create(
            document=self,
            number=last + 1,
            body_md=self.body_md,
            body_html=self.body_html,
            change_note=change_note,
            author=author,
        )


class Revision(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="revisions")
    number = models.PositiveIntegerField()
    body_md = models.TextField()
    body_html = models.TextField()
    change_note = models.CharField(max_length=200)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="revisions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["document", "number"], name="unique_revision_number")]

    def __str__(self):
        return f"{self.document.number} r{self.number}"


class Attachment(models.Model):
    """A file in a document's file list. Inherits the document's access rule; not versioned."""

    class Kind(models.TextChoices):
        IMAGE = "image", "Image"
        PDF = "pdf", "PDF"
        TEXT = "text", "Text"
        CSV = "csv", "CSV"

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to=storage_name, max_length=200)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=5, choices=Kind.choices)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attachments")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["document", "name"], name="unique_attachment_name")]

    def __str__(self):
        return f"{self.document.number} / {self.name}"


class AppendOnlyError(Exception):
    pass


class AuditLogQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise AppendOnlyError("Audit log rows cannot be changed.")

    def delete(self):
        raise AppendOnlyError("Audit log rows cannot be deleted.")


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    action = models.CharField(max_length=40)
    target_type = models.CharField(max_length=40, blank=True)
    target_id = models.CharField(max_length=40, blank=True)
    allowed = models.BooleanField()
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action} {'allowed' if self.allowed else 'denied'}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AppendOnlyError("Audit log rows cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Audit log rows cannot be deleted.")

    @classmethod
    def record(cls, actor, action, target=None, allowed=True, request=None, target_type="", target_id=""):
        """Pass a target object, or target_type and target_id when the object must not be loaded (hidden docs)."""
        user = actor if getattr(actor, "is_authenticated", False) else None
        return cls.objects.create(
            actor=user,
            action=action,
            # _meta, not type(): request.user is a lazy wrapper whose type name is "SimpleLazyObject".
            target_type=target._meta.object_name if target is not None else target_type,
            target_id=str(target.pk) if target is not None else str(target_id),
            allowed=allowed,
            ip=client_ip(request) if request is not None else None,
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:300] if request is not None else "",
        )


def browser_label(user_agent):
    """A short "Chrome on Windows" style name for a User-Agent string, so a person can tell visitors apart."""
    ua = user_agent or ""
    if not ua:
        return ""
    browser = next(
        (name for key, name in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"),
                                ("Chrome/", "Chrome"), ("Safari/", "Safari")) if key in ua),
        "Other browser",
    )
    system = next(
        (name for key, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"),
                                ("Windows", "Windows"), ("Mac OS X", "Mac"), ("CrOS", "ChromeOS"),
                                ("Linux", "Linux")) if key in ua),
        "unknown system",
    )
    return f"{browser} on {system}"


def client_ip(request):
    """The client's address, by the same trusted-proxy rule (NUM_PROXIES) the sign-in rate limit uses."""
    meta = request.META
    ip = meta.get("REMOTE_ADDR")
    hops = [hop.strip() for hop in meta.get("HTTP_X_FORWARDED_FOR", "").split(",") if hop.strip()]
    if api_settings.NUM_PROXIES and hops:
        ip = hops[-min(api_settings.NUM_PROXIES, len(hops))]
    try:
        validate_ipv46_address(ip)
    except ValidationError:
        return None
    return ip
