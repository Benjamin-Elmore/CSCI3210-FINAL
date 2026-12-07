"""Document files: list, upload, preview/download, delete. Files share their document's access rule:
every route starts from visible_or_404, so a file on a hidden document is a 404 like the document."""

from csp.constants import SELF
from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import FileResponse
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, parser_classes
from rest_framework.exceptions import NotFound
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from core import files, policy
from core.authentication import BearerTokenAuthentication, SignedFileLinkAuthentication
from core.document_views import denied, visible_or_404
from core.models import Attachment, AuditLog
from core.serializers import AttachmentSerializer

PREVIEW_KINDS = {files.IMAGE, files.PDF, files.TEXT, files.CSV}


def listing(request, doc):
    qs = doc.attachments.select_related("uploaded_by", "document__project")
    return AttachmentSerializer(qs, many=True, context={"request": request}).data


@api_view(["GET", "POST"])
@parser_classes([MultiPartParser, JSONParser])
def document_files(request, pk):
    if request.method == "POST":
        return upload(request, pk)
    doc = visible_or_404(request, pk, "file.list")
    return Response(
        {
            "files": listing(request, doc),
            "can_upload": policy.can_upload(request.user, doc),
            "allowed": files.allowed_list(),
            "max_bytes": settings.ATTACHMENT_MAX_BYTES,
        }
    )


def upload(request, pk):
    doc = visible_or_404(request, pk, "file.upload")
    if not policy.can_upload(request.user, doc):
        return denied(request, "file.upload", doc, "Adding files needs edit access to this document's section.")
    incoming = request.FILES.get("file")
    if incoming is None:
        return Response({"file": ["Choose a file to upload."]}, status=status.HTTP_400_BAD_REQUEST)
    try:
        name, kind, content_type, sha256 = files.check_upload(incoming, settings.ATTACHMENT_MAX_BYTES)
    except files.UploadError as exc:
        AuditLog.record(request.user, "file.upload", target=doc, allowed=False, request=request)
        return Response({"file": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)

    taken = {n.lower() for n in doc.attachments.values_list("name", flat=True)}
    attachment = Attachment(
        document=doc,
        name=files.unique_name(name, taken),
        kind=kind,
        content_type=content_type,
        size=incoming.size,
        sha256=sha256,
        uploaded_by=request.user,
    )
    try:
        with transaction.atomic():
            attachment.file.save(attachment.name, incoming, save=False)
            attachment.save()
    except IntegrityError:  # same name uploaded twice at once
        attachment.file.delete(save=False)
        return Response({"file": ["A file with that name was just added. Try again."]}, status=status.HTTP_409_CONFLICT)
    AuditLog.record(request.user, "file.upload", target=attachment, request=request)
    return Response(AttachmentSerializer(attachment, context={"request": request}).data, status=status.HTTP_201_CREATED)


def attachment_or_404(doc, file_id):
    attachment = doc.attachments.select_related("uploaded_by").filter(pk=file_id).first()
    if attachment is None:
        raise NotFound()
    return attachment


@api_view(["GET", "DELETE"])
def document_file(request, pk, file_id):
    action = "file.delete" if request.method == "DELETE" else "file.info"
    doc = visible_or_404(request, pk, action)
    attachment = attachment_or_404(doc, file_id)
    if request.method == "GET":
        return Response(AttachmentSerializer(attachment, context={"request": request}).data)
    if not policy.can_delete_file(request.user, doc, attachment):
        message = "Only the uploader, the author or a Project Lead can remove this file."
        return denied(request, "file.delete", doc, message)
    AuditLog.record(request.user, "file.delete", target=attachment, request=request)
    attachment.file.delete(save=False)
    attachment.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@authentication_classes([SignedFileLinkAuthentication, BearerTokenAuthentication])
def file_content(request, pk, file_id):
    """The bytes. Inline for previews (?download=1 forces a download). Never cached: content is classified."""
    download = request.query_params.get("download") == "1"
    action = "file.download" if download else "file.view"
    doc = visible_or_404(request, pk, action)
    attachment = attachment_or_404(doc, file_id)
    try:
        handle = attachment.file.open("rb")
    except FileNotFoundError as exc:
        raise NotFound("The stored file is missing.") from exc
    AuditLog.record(request.user, action, target=attachment, request=request)
    response = FileResponse(
        handle,
        content_type=attachment.content_type,
        as_attachment=download or attachment.kind not in PREVIEW_KINDS,
        filename=attachment.name,
    )
    response["Cache-Control"] = "private, no-store"
    # Only this response may be framed, by this site and the frontend's (GitHub Pages), so previews can sit in
    # an <iframe>. CSP frame-ancestors decides; X-Frame-Options can't name another site, so it is dropped.
    response.xframe_options_exempt = True
    response._csp_replace = {"frame-ancestors": [SELF, *settings.CORS_ALLOWED_ORIGINS]}
    if attachment.kind == files.PDF and not download:
        # Chrome's built-in PDF viewer runs inside the PDF response and is blocked by any CSP that sets
        # default-src/object-src, so inline PDFs go out without one. Upload checks guarantee these bytes start
        # with %PDF-, the content type is fixed to application/pdf, and nosniff stops reinterpretation.
        # Even a lone frame-ancestors blanks the viewer, and X-Frame-Options can't name the Pages site, so these
        # can be framed anywhere; the link is signed for one user and one file and dies after 10 minutes.
        response._csp_exempt = True
    return response
