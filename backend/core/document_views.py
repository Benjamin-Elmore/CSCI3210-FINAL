"""Document, revision and project endpoints. Every read starts from Document.objects.visible_to(user);
every write asks core.policy. Hidden documents are a 404, never a 403, so their existence doesn't leak."""

from django.db.models import Q
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from core import policy
from core.models import AuditLog, Clearance, DocStatus, DocType, Document, Project, Section
from core.serializers import (
    DocumentDetailSerializer,
    DocumentListSerializer,
    DocumentWriteSerializer,
    RevisionDetailSerializer,
    RevisionSerializer,
)

SECTION_ERROR = "Choose a section you have access to."
READ_ONLY = "You can read this document but not edit it: that needs access to its section."
SEARCH_MAX = 100


def denied(request, action, doc, message, code=status.HTTP_403_FORBIDDEN, fields=None):
    AuditLog.record(request.user, action, target=doc, allowed=False, request=request)
    return Response(fields or {"detail": message}, status=code)


def visible_or_404(request, pk, action):
    doc = Document.objects.visible_to(request.user).select_related("project", "section", "author").filter(pk=pk).first()
    if doc is None:
        # Logged by id only: loading the row would be reading a document this user may not see.
        AuditLog.record(request.user, action, allowed=False, request=request, target_type="Document", target_id=pk)
        raise NotFound()
    return doc


def detail(request, doc, code=status.HTTP_200_OK):
    return Response(DocumentDetailSerializer(doc, context={"request": request}).data, status=code)


def clearance_error(user):
    return f"Can't be above your clearance ({Clearance(user.clearance).label})."


@api_view(["GET", "POST"])
def documents(request):
    if request.method == "POST":
        return create_document(request)

    params = request.query_params
    qs = Document.objects.visible_to(request.user).select_related("project", "section", "author")
    errors = {}

    q = params.get("q", "").strip()
    if len(q) > SEARCH_MAX:
        errors["q"] = [f"Keep searches under {SEARCH_MAX} characters."]
    elif q:
        qs = qs.filter(Q(title__icontains=q) | Q(number__icontains=q) | Q(body_md__icontains=q))
    if project := params.get("project"):
        qs = qs.filter(project__code=project.upper())
    if section := params.get("section"):
        if section.isdigit():
            qs = qs.filter(section_id=int(section))
        else:
            errors["section"] = ["Unknown section."]
    for name, field, allowed in (
        ("level", "classification", {str(v) for v in Clearance.values}),
        ("type", "doc_type", set(DocType.values)),
        ("status", "status", set(DocStatus.values)),
    ):
        if value := params.get(name):
            if value in allowed:
                qs = qs.filter(**{field: int(value) if name == "level" else value})
            else:
                errors[name] = [f"Unknown {name}."]
    if errors:
        return Response(errors, status=status.HTTP_400_BAD_REQUEST)
    return Response(DocumentListSerializer(qs, many=True).data)


def create_document(request):
    serializer = DocumentWriteSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    user = request.user
    section = Section.objects.select_related("project").filter(pk=data["section"]).first()
    if section is None or not policy.can_create(user, section, data["classification"]):
        if section is not None and policy.can_access_section(user, section):
            fields = {"classification": [clearance_error(user)]}
        else:
            fields = {"section": [SECTION_ERROR]}
        return denied(request, "doc.create", section, "", status.HTTP_400_BAD_REQUEST, fields)
    doc = Document(
        title=data["title"],
        project=section.project,
        section=section,
        classification=data["classification"],
        doc_type=data["doc_type"],
        status=data["status"],
        author=user,
        body_md=data["body_md"],
    )
    doc.save_revision(user, data.get("change_note") or "Initial draft")
    AuditLog.record(user, "doc.create", target=doc, request=request)
    return detail(request, doc, status.HTTP_201_CREATED)


@api_view(["GET", "PATCH", "DELETE"])
def document(request, pk):
    if request.method == "PATCH":
        return edit_document(request, pk)
    if request.method == "DELETE":
        return archive_document(request, pk)
    doc = visible_or_404(request, pk, "doc.view")
    AuditLog.record(request.user, "doc.view", target=doc, request=request)
    return detail(request, doc)


def edit_document(request, pk):
    user = request.user
    doc = visible_or_404(request, pk, "doc.edit")
    if not policy.can_edit(user, doc):
        return denied(request, "doc.edit", doc, READ_ONLY)

    serializer = DocumentWriteSerializer(data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    if not data.get("change_note", "").strip():
        return Response({"change_note": ["Describe what changed."]}, status=status.HTTP_400_BAD_REQUEST)

    new_section = None
    if "section" in data:
        new_section = Section.objects.select_related("project").filter(pk=data["section"]).first()
        if new_section is None or not policy.can_edit(user, doc, new_section=new_section):
            return denied(request, "doc.edit", doc, "", status.HTTP_400_BAD_REQUEST, {"section": [SECTION_ERROR]})
    new_level = data.get("classification")
    if new_level is not None and not policy.can_edit(user, doc, new_classification=new_level):
        fields = {"classification": [clearance_error(user)]}
        return denied(request, "doc.edit", doc, "", status.HTTP_400_BAD_REQUEST, fields)

    for field in ("title", "classification", "doc_type", "status", "body_md"):
        if field in data:
            setattr(doc, field, data[field])
    if new_section is not None:
        doc.section = new_section
    doc.save_revision(user, data["change_note"].strip())
    AuditLog.record(user, "doc.edit", target=doc, request=request)
    return detail(request, doc)


def archive_document(request, pk):
    doc = visible_or_404(request, pk, "doc.archive")
    if not policy.can_archive(request.user, doc):
        return denied(request, "doc.archive", doc, "Only the author or a Project Lead on this project can archive it.")
    # Soft delete: the row and its revisions stay for the audit trail, but no one can see it again.
    doc.archived = True
    doc.save(update_fields=["archived", "updated_at"])
    AuditLog.record(request.user, "doc.archive", target=doc, request=request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
def revisions(request, pk):
    doc = visible_or_404(request, pk, "revision.list")
    return Response(RevisionSerializer(doc.revisions.select_related("author"), many=True).data)


def revision_or_404(doc, number):
    revision = doc.revisions.select_related("author").filter(number=number).first()
    if revision is None:
        raise NotFound()
    return revision


@api_view(["GET"])
def revision(request, pk, number):
    doc = visible_or_404(request, pk, "revision.view")
    rev = revision_or_404(doc, number)
    AuditLog.record(request.user, "revision.view", target=rev, request=request)
    return Response(RevisionDetailSerializer(rev).data)


@api_view(["POST"])
def restore_revision(request, pk, number):
    doc = visible_or_404(request, pk, "revision.restore")
    rev = revision_or_404(doc, number)
    if not policy.can_edit(request.user, doc):
        return denied(request, "revision.restore", doc, "Restoring needs edit access to this document.")
    # Restoring never rewrites history: the old body becomes a new revision on top.
    doc.body_md = rev.body_md
    doc.save_revision(request.user, f"Restored revision {rev.number}")
    AuditLog.record(request.user, "revision.restore", target=doc, request=request)
    return detail(request, doc)


@api_view(["GET"])
def projects(request):
    """Projects you're read into, with the sections you can create documents in."""
    user = request.user
    read_in = policy.active_read_ins(user).values("project_id")
    result = []
    for project in Project.objects.filter(pk__in=read_in).prefetch_related("sections__project"):
        sections = [{"id": s.id, "name": s.name} for s in project.sections.all() if policy.can_access_section(user, s)]
        result.append({"code": project.code, "name": project.name, "sections": sections})
    return Response(result)
