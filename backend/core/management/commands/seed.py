import os
import shutil
from pathlib import Path

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core import demo, files
from core.models import Attachment, Document, Project, ReadIn, Section, Team, User


class Command(BaseCommand):
    help = "Build the fictional demo world: projects, teams, sections, users, read-ins and documents."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Wipe the whole database first (DEBUG only).")
        parser.add_argument(
            "--if-empty", action="store_true", help="Do nothing if the database already has users (for deploys)."
        )

    def handle(self, *args, reset, if_empty, **options):
        if if_empty and not reset and User.objects.exists():
            self.stdout.write("Database already has users; seed skipped.")
            return
        if reset:
            if not settings.DEBUG:
                raise CommandError("--reset is only allowed with DJANGO_DEBUG=1.")
            call_command("flush", interactive=False, verbosity=0)
            self.clear_media()
        elif User.objects.exists():
            raise CommandError("Database already has users. Use --reset to rebuild the demo world.")

        passwords = self.passwords()
        with transaction.atomic():
            self.build(passwords)
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Project.objects.count()} projects, {Team.objects.count()} teams, "
                f"{Section.objects.count()} sections, {User.objects.count()} users, "
                f"{Document.objects.count()} documents, {Attachment.objects.count()} files."
            )
        )

    def passwords(self):
        if settings.DEBUG:
            return {name: spec[0] for name, spec in demo.USERS.items()}
        # Production: one strong shared password from the environment, never the published demo ones.
        password = os.environ.get("SEED_PASSWORD", "")
        if not password or password in demo.DEMO_PASSWORDS:
            raise CommandError("Set SEED_PASSWORD (not a demo password) to seed with DJANGO_DEBUG off.")
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        passwords = {name: password for name in demo.USERS}
        # chief, the private officer, gets its own password so the shared test logins can't sign in as it.
        chief = os.environ.get("CHIEF_PASSWORD", "")
        if not chief or chief in demo.DEMO_PASSWORDS or chief == password:
            raise CommandError("Set CHIEF_PASSWORD (not a demo password or SEED_PASSWORD) when DJANGO_DEBUG is off.")
        try:
            validate_password(chief)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        passwords["chief"] = chief
        return passwords

    def build(self, passwords):
        projects, teams, sections = {}, {}, {}
        for code, (name, description, section_map) in demo.PROJECTS.items():
            project = Project.objects.create(code=code, name=name, description=description)
            projects[code] = project
            for discipline in (demo.SW, demo.EE, demo.ME):
                teams[f"{code}-{discipline}"] = Team.objects.create(project=project, discipline=discipline)
            for section_name, disciplines in section_map.items():
                section = Section.objects.create(project=project, name=section_name)
                section.teams.set(teams[f"{code}-{d}"] for d in disciplines)
                sections[(code, section_name)] = section

        users = {}
        for username, (_, role, clearance, _, team_names) in demo.USERS.items():
            user = User(username=username, role=role, clearance=clearance)
            user.set_password(passwords[username])
            user.save()
            for team_name in team_names:
                teams[team_name].members.add(user)
            users[username] = user

        officer = users["officer"]
        now = timezone.now()
        for username, (*_, read_into, _) in demo.USERS.items():
            for code in read_into:
                ReadIn.objects.create(
                    user=users[username],
                    project=projects[code],
                    status=ReadIn.Status.ACTIVE,
                    requested_by=officer,
                    approved_by=officer,
                    approved_at=now,
                )
        for username, code, requester in demo.PENDING_READ_INS:
            ReadIn.objects.create(user=users[username], project=projects[code], requested_by=users[requester])

        for i, (code, section_name, title, doc_type, level, status, author, body, attachments) in enumerate(
            demo.DOCUMENTS
        ):
            doc = Document(
                title=title,
                project=projects[code],
                section=sections[(code, section_name)],
                classification=level,
                doc_type=doc_type,
                status=status,
                author=users[author],
            )
            revisions = i % 3 + 1
            for rev in range(1, revisions + 1):
                doc.body_md = demo.body_for(title, body, rev, revisions)
                doc.save_revision(users[author], demo.CHANGE_NOTES[rev - 1])
            for relative in attachments:
                self.attach(doc, demo.FILES_DIR / relative, users[author])

    def attach(self, doc, path, uploader):
        """Add a demo file through the same checks as a real upload."""
        with path.open("rb") as handle:
            upload = File(handle, name=path.name)
            name, kind, content_type, sha256 = files.check_upload(upload, settings.ATTACHMENT_MAX_BYTES)
            attachment = Attachment(
                document=doc, name=name, kind=kind, content_type=content_type, size=upload.size, sha256=sha256,
                uploaded_by=uploader,
            )
            attachment.file.save(name, upload, save=False)
            attachment.save()

    def clear_media(self):
        """--reset only: remove previously uploaded files (only the attachments folder under MEDIA_ROOT)."""
        folder = Path(settings.MEDIA_ROOT) / "attachments"
        if folder.is_dir():
            shutil.rmtree(folder)
