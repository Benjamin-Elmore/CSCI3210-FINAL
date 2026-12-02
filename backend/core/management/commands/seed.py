import os

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core import demo
from core.models import Document, Project, ReadIn, Section, Team, User


class Command(BaseCommand):
    help = "Build the fictional demo world: projects, teams, sections, users, read-ins and documents."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Wipe the whole database first (DEBUG only).")

    def handle(self, *args, reset, **options):
        if reset:
            if not settings.DEBUG:
                raise CommandError("--reset is only allowed with DJANGO_DEBUG=1.")
            call_command("flush", interactive=False, verbosity=0)
        elif User.objects.exists():
            raise CommandError("Database already has users. Use --reset to rebuild the demo world.")

        passwords = self.passwords()
        with transaction.atomic():
            self.build(passwords)
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Project.objects.count()} projects, {Team.objects.count()} teams, "
                f"{Section.objects.count()} sections, {User.objects.count()} users, "
                f"{Document.objects.count()} documents."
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
        return {name: password for name in demo.USERS}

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

        for i, (code, section_name, title, doc_type, level, status, author) in enumerate(demo.DOCUMENTS):
            doc = Document(
                title=title,
                project=projects[code],
                section=sections[(code, section_name)],
                classification=level,
                doc_type=doc_type,
                status=status,
                author=users[author],
            )
            for rev in range(1, i % 3 + 2):
                doc.body_md = demo.body_for(title, section_name, rev)
                doc.save_revision(users[author], demo.CHANGE_NOTES[rev - 1])
