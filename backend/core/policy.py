"""The access rule. Every other module asks this one; nothing else decides who can see a document.

can_view(user, doc) =
    not doc.archived
    AND user.clearance >= doc.classification
    AND ( doc.classification == L0
          OR ( active read-in to doc.project
               AND ( user is a Lead  OR  user is on a team granted doc.section ) ) )

can_view and visible_documents state the same rule twice (Python for one object, SQL for a list);
the rule-table tests check every case against both so they cannot drift apart.
"""

from django.db.models import Q
from django.utils import timezone

from core.models import Clearance, Document, ReadIn, Section


def _usable(user):
    return user is not None and user.is_authenticated and user.is_active


def active_read_ins(user):
    now = timezone.now()
    return ReadIn.objects.filter(user=user, status=ReadIn.Status.ACTIVE).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    )


def has_active_read_in(user, project):
    return _usable(user) and active_read_ins(user).filter(project=project).exists()


def is_lead_on(user, project):
    return _usable(user) and user.is_lead and has_active_read_in(user, project)


def can_access_section(user, section):
    """Read in to the section's project, and either a Lead or on one of the section's teams."""
    if not has_active_read_in(user, section.project):
        return False
    return user.is_lead or section.teams.filter(members=user).exists()


def can_view(user, doc):
    if not _usable(user) or doc.archived or user.clearance < doc.classification:
        return False
    if doc.classification == Clearance.L0:
        return True
    return can_access_section(user, doc.section)


def visible_documents(user, queryset=None):
    qs = Document.objects.all() if queryset is None else queryset
    if not _usable(user):
        return qs.none()
    qs = qs.filter(archived=False, classification__lte=user.clearance)
    read_in_projects = active_read_ins(user).values("project_id")
    need_to_know = Q(project_id__in=read_in_projects)
    if not user.is_lead:
        need_to_know &= Q(section_id__in=Section.objects.filter(teams__members=user).values("id"))
    return qs.filter(Q(classification=Clearance.L0) | need_to_know)


def can_create(user, section, classification):
    """New documents need a section you can access and no write-up past your own clearance, even at L0."""
    return _usable(user) and classification <= user.clearance and can_access_section(user, section)


def can_edit(user, doc, new_classification=None, new_section=None):
    if not can_view(user, doc):
        return False
    if new_classification is not None and new_classification > user.clearance:
        return False
    # A section move must land in a section of the same project that you can access.
    if new_section is not None and new_section != doc.section:
        return new_section.project_id == doc.project_id and can_access_section(user, new_section)
    # L0 documents are visible to everyone; editing still needs need-to-know.
    return can_access_section(user, doc.section)


def can_archive(user, doc):
    return can_edit(user, doc) and (doc.author_id == user.id or is_lead_on(user, doc.project))


def can_upload(user, doc):
    """Adding files is an edit: it needs the same section access as changing the text."""
    return can_edit(user, doc)


def can_delete_file(user, doc, attachment):
    """Whoever uploaded it, the document's author, or a Lead on the project, provided they can still edit."""
    if not can_edit(user, doc):
        return False
    return attachment.uploaded_by_id == user.id or doc.author_id == user.id or is_lead_on(user, doc.project)
