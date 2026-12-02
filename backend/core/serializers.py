from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from core import policy
from core.models import Clearance, DocStatus, DocType, Document, ReadIn, Revision, Role, User


class ReadInSummarySerializer(serializers.ModelSerializer):
    project_code = serializers.CharField(source="project.code")
    project_name = serializers.CharField(source="project.name")

    class Meta:
        model = ReadIn
        fields = ["project_code", "project_name", "approved_at", "expires_at"]


class MeSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    clearance_label = serializers.CharField(source="get_clearance_display", read_only=True)
    read_ins = serializers.SerializerMethodField()
    teams = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "role", "role_label", "clearance", "clearance_label", "bio", "read_ins", "teams"]
        # Only the bio is editable here; role, clearance and read-ins are changed by a Security Officer.
        read_only_fields = ["id", "username", "role", "clearance"]

    def get_read_ins(self, user):
        active = policy.active_read_ins(user).select_related("project").order_by("project__code")
        return ReadInSummarySerializer(active, many=True).data

    def get_teams(self, user):
        return [team.name for team in user.teams.select_related("project")]


class RegisterSerializer(serializers.Serializer):
    username = serializers.RegexField(
        r"^[A-Za-z0-9_.-]{3,30}$",
        error_messages={"invalid": "Use 3-30 letters, numbers, dots, dashes or underscores."},
    )
    password = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("That username is taken.")
        return value

    def validate(self, data):
        try:
            validate_password(data["password"], User(username=data["username"]))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return data

    def create(self, validated_data):
        # New accounts always start as L0 Engineers with no read-ins, whatever the request sends.
        return User.objects.create_user(
            username=validated_data["username"],
            password=validated_data["password"],
            role=Role.ENGINEER,
            clearance=Clearance.L0,
        )


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class DocumentListSerializer(serializers.ModelSerializer):
    project = serializers.CharField(source="project.code")
    section = serializers.CharField(source="section.name")
    section_id = serializers.IntegerField()
    author = serializers.CharField(source="author.username")
    classification_label = serializers.CharField(source="get_classification_display")
    doc_type_label = serializers.CharField(source="get_doc_type_display")
    status_label = serializers.CharField(source="get_status_display")

    class Meta:
        model = Document
        fields = [
            "id", "number", "title", "project", "section", "section_id", "classification", "classification_label",
            "doc_type", "doc_type_label", "status", "status_label", "author", "updated_at",
        ]


class DocumentDetailSerializer(DocumentListSerializer):
    project_name = serializers.CharField(source="project.name")
    revision_count = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    can_archive = serializers.SerializerMethodField()

    class Meta(DocumentListSerializer.Meta):
        fields = DocumentListSerializer.Meta.fields + [
            "project_name", "body_md", "body_html", "created_at", "revision_count", "can_edit", "can_archive",
        ]

    # The UI uses these flags to show or hide buttons; the API re-checks the policy on every write.
    def get_can_edit(self, doc):
        return policy.can_edit(self.context["request"].user, doc)

    def get_can_archive(self, doc):
        return policy.can_archive(self.context["request"].user, doc)

    def get_revision_count(self, doc):
        return doc.revisions.count()


class DocumentWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    section = serializers.IntegerField(min_value=1)
    classification = serializers.ChoiceField(choices=Clearance.choices)
    doc_type = serializers.ChoiceField(choices=DocType.choices)
    status = serializers.ChoiceField(choices=DocStatus.choices)
    body_md = serializers.CharField(max_length=50_000, trim_whitespace=False)
    change_note = serializers.CharField(max_length=200, required=False)


class RevisionSerializer(serializers.ModelSerializer):
    author = serializers.CharField(source="author.username")

    class Meta:
        model = Revision
        fields = ["number", "change_note", "author", "created_at"]


class RevisionDetailSerializer(RevisionSerializer):
    class Meta(RevisionSerializer.Meta):
        fields = RevisionSerializer.Meta.fields + ["body_md", "body_html"]
