from datetime import timedelta

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
from django.utils import timezone

from core import policy
from core.models import Clearance, Document, Project, ReadIn, Role, Section, Team, User

L0, L1, L2, L3 = Clearance.L0, Clearance.L1, Clearance.L2, Clearance.L3


class PolicyWorld(TestCase):
    """Two projects. P: sections sw (SW team), ee (EE team), int (SW + EE). Q: section qsw (SW team)."""

    @classmethod
    def setUpTestData(cls):
        now = timezone.now()
        cls.p = Project.objects.create(code="PPP", name="P")
        cls.q = Project.objects.create(code="QQQ", name="Q")
        p_sw = Team.objects.create(project=cls.p, discipline="SW")
        p_ee = Team.objects.create(project=cls.p, discipline="EE")
        q_sw = Team.objects.create(project=cls.q, discipline="SW")
        cls.sec = {
            "sw": Section.objects.create(project=cls.p, name="Software"),
            "ee": Section.objects.create(project=cls.p, name="Electrical"),
            "int": Section.objects.create(project=cls.p, name="Integration"),
            "qsw": Section.objects.create(project=cls.q, name="Q Software"),
        }
        cls.sec["sw"].teams.set([p_sw])
        cls.sec["ee"].teams.set([p_ee])
        cls.sec["int"].teams.set([p_sw, p_ee])
        cls.sec["qsw"].teams.set([q_sw])

        def user(name, clearance, role=Role.ENGINEER, teams=(), read_in=None, **read_in_fields):
            u = User.objects.create_user(name, password="x", clearance=clearance, role=role)
            for t in teams:
                t.members.add(u)
            if read_in is not None:
                fields = {"status": ReadIn.Status.ACTIVE, **read_in_fields}
                ReadIn.objects.create(user=u, project=read_in, requested_by=u, **fields)
            return u

        cls.users = {
            "sw2": user("sw2", L2, teams=[p_sw, q_sw], read_in=cls.p),
            "sw1": user("sw1", L1, teams=[p_sw], read_in=cls.p),
            "ee3": user("ee3", L3, teams=[p_ee], read_in=cls.p),
            "lead3": user("lead3", L3, Role.LEAD, read_in=cls.p),
            "lead1": user("lead1", L1, Role.LEAD, read_in=cls.p),
            "lead_noread": user("lead_noread", L3, Role.LEAD),
            "team_only": user("team_only", L3, teams=[p_sw]),
            "requested": user("requested", L3, teams=[p_sw], read_in=cls.p, status=ReadIn.Status.REQUESTED),
            "revoked": user("revoked", L3, teams=[p_sw], read_in=cls.p, status=ReadIn.Status.REVOKED),
            "expired": user("expired", L3, teams=[p_sw], read_in=cls.p, expires_at=now - timedelta(minutes=1)),
            "future": user("future", L3, teams=[p_sw], read_in=cls.p, expires_at=now + timedelta(days=1)),
            "officer": user("officer", L3, Role.SECURITY_OFFICER),
            "l0": user("l0", L0),
            "inactive": user("inactive", L3, teams=[p_sw], read_in=cls.p),
        }
        cls.users["inactive"].is_active = False
        cls.users["inactive"].save()
        cls.users["anon"] = AnonymousUser()

        author = cls.users["lead3"]

        def doc(key, section, level, archived=False):
            s = cls.sec[section]
            return Document.objects.create(
                number=key, title=key, project=s.project, section=s, classification=level,
                doc_type="SPEC", author=author, body_md="x", body_html="<p>x</p>", archived=archived,
            )

        cls.docs = {
            "sw_L0": doc("sw_L0", "sw", L0),
            "sw_L1": doc("sw_L1", "sw", L1),
            "sw_L2": doc("sw_L2", "sw", L2),
            "sw_L3": doc("sw_L3", "sw", L3),
            "ee_L1": doc("ee_L1", "ee", L1),
            "int_L2": doc("int_L2", "int", L2),
            "qsw_L1": doc("qsw_L1", "qsw", L1),
            "qsw_L0": doc("qsw_L0", "qsw", L0),
            "archived_L0": doc("archived_L0", "sw", L0, archived=True),
            "archived_L1": doc("archived_L1", "sw", L1, archived=True),
        }


# (user, document, can view?, why)
VIEW_CASES = [
    ("sw2", "sw_L1", True, "cleared, read in, on the section's team"),
    ("sw2", "sw_L2", True, "clearance equal to classification"),
    ("sw2", "sw_L3", False, "classification above clearance"),
    ("sw2", "int_L2", True, "shared section grants the SW team"),
    ("sw2", "ee_L1", False, "read in, but not on the EE team"),
    ("sw2", "qsw_L1", False, "on Q's team but not read into Q"),
    ("sw2", "qsw_L0", True, "L0 needs no read-in"),
    ("sw1", "sw_L1", True, "L1 user, L1 doc"),
    ("sw1", "sw_L2", False, "L1 user, L2 doc"),
    ("sw1", "int_L2", False, "shared section still checks clearance"),
    ("ee3", "ee_L1", True, "EE member sees EE section"),
    ("ee3", "int_L2", True, "EE is granted the shared section"),
    ("ee3", "sw_L1", False, "EE member cannot see SW section"),
    ("lead3", "sw_L3", True, "Lead sees every section of a project they're read into"),
    ("lead3", "ee_L1", True, "Lead sees every section"),
    ("lead3", "qsw_L1", False, "Lead of P has no read-in to Q"),
    ("lead1", "sw_L2", False, "Leads still need clearance"),
    ("lead1", "ee_L1", True, "Lead at L1 sees L1 in any section"),
    ("lead_noread", "sw_L1", False, "Lead role without a read-in grants nothing"),
    ("lead_noread", "sw_L0", True, "L0 visible to everyone signed in"),
    ("team_only", "sw_L1", False, "team membership alone grants nothing"),
    ("requested", "sw_L1", False, "requested read-in is not active"),
    ("revoked", "sw_L1", False, "revoked read-in"),
    ("expired", "sw_L1", False, "expired read-in"),
    ("future", "sw_L1", True, "expiry in the future"),
    ("officer", "sw_L1", False, "Security Officer has no read-in"),
    ("officer", "sw_L0", True, "Security Officer sees L0 only"),
    ("l0", "sw_L0", True, "L0 user sees L0"),
    ("l0", "sw_L1", False, "L0 user cannot see L1"),
    ("sw2", "archived_L1", False, "archived hidden from team members"),
    ("lead3", "archived_L1", False, "archived hidden from Leads"),
    ("l0", "archived_L0", False, "archived hidden even at L0"),
    ("inactive", "sw_L1", False, "inactive account"),
    ("inactive", "sw_L0", False, "inactive account sees nothing"),
    ("anon", "sw_L0", False, "signed-out user sees nothing"),
]


class ViewRuleTable(PolicyWorld):
    def test_can_view_and_visible_documents_agree_with_the_table(self):
        for user_key, doc_key, expected, why in VIEW_CASES:
            user, doc = self.users[user_key], self.docs[doc_key]
            with self.subTest(user=user_key, doc=doc_key, why=why):
                self.assertEqual(policy.can_view(user, doc), expected)
                self.assertEqual(Document.objects.visible_to(user).filter(pk=doc.pk).exists(), expected)

    def test_every_user_and_document_pair_agrees(self):
        # Beyond the table: Python and SQL versions of the rule never disagree.
        for user_key, user in self.users.items():
            visible = set(Document.objects.visible_to(user).values_list("pk", flat=True))
            for doc in self.docs.values():
                with self.subTest(user=user_key, doc=doc.number):
                    self.assertEqual(policy.can_view(user, doc), doc.pk in visible)

    def test_visible_to_has_no_duplicates(self):
        # sw2 is on two teams; a join-based filter would repeat rows.
        qs = Document.objects.visible_to(self.users["sw2"])
        self.assertEqual(qs.count(), qs.distinct().count())


# (user, section, classification, can create?, why)
CREATE_CASES = [
    ("sw2", "sw", L2, True, "own section, at clearance"),
    ("sw2", "sw", L3, False, "no write-up past clearance"),
    ("sw2", "int", L1, True, "shared section"),
    ("sw2", "ee", L1, False, "not on the EE team"),
    ("sw2", "qsw", L0, False, "L0 creation still needs a read-in"),
    ("lead3", "ee", L3, True, "Lead creates in any section of the project"),
    ("lead_noread", "sw", L1, False, "Lead without read-in"),
    ("team_only", "sw", L0, False, "team only, no read-in"),
    ("officer", "sw", L0, False, "Security Officer without read-in"),
    ("l0", "sw", L0, False, "no read-in"),
    ("anon", "sw", L0, False, "signed out"),
]


class CreateRuleTable(PolicyWorld):
    def test_can_create(self):
        for user_key, section_key, level, expected, why in CREATE_CASES:
            with self.subTest(user=user_key, section=section_key, level=level, why=why):
                self.assertEqual(policy.can_create(self.users[user_key], self.sec[section_key], level), expected)


class EditAndArchiveRules(PolicyWorld):
    def test_edit(self):
        u, d, s = self.users, self.docs, self.sec
        cases = [
            (u["sw2"], d["sw_L1"], {}, True, "visible and need-to-know"),
            (u["sw2"], d["sw_L1"], {"new_classification": L2}, True, "raise to own clearance"),
            (u["sw2"], d["sw_L1"], {"new_classification": L3}, False, "raise past own clearance"),
            (u["sw2"], d["sw_L1"], {"new_section": s["int"]}, True, "move to another section you can access"),
            (u["sw2"], d["sw_L1"], {"new_section": s["ee"]}, False, "move into a section you cannot access"),
            (u["sw2"], d["sw_L1"], {"new_section": s["qsw"]}, False, "move to another project"),
            (u["sw2"], d["ee_L1"], {}, False, "not visible"),
            (u["l0"], d["sw_L0"], {}, False, "L0 is visible to all but editing needs need-to-know"),
            (u["officer"], d["sw_L0"], {}, False, "Security Officer cannot edit content"),
            (u["lead3"], d["ee_L1"], {}, True, "Lead edits any section"),
            (u["sw2"], d["archived_L1"], {}, False, "archived"),
        ]
        for user, doc, kwargs, expected, why in cases:
            with self.subTest(why=why):
                self.assertEqual(policy.can_edit(user, doc, **kwargs), expected)

    def test_archive_is_author_or_lead(self):
        own = Document.objects.create(
            number="own", title="own", project=self.p, section=self.sec["sw"], classification=L1,
            doc_type="SPEC", author=self.users["sw2"], body_md="x", body_html="x",
        )
        self.assertTrue(policy.can_archive(self.users["sw2"], own), "author")
        self.assertFalse(policy.can_archive(self.users["sw1"], own), "teammate, not author")
        self.assertTrue(policy.can_archive(self.users["lead3"], own), "Lead read into the project")
        self.assertFalse(policy.can_archive(self.users["lead_noread"], own), "Lead without read-in")
        self.assertFalse(policy.can_archive(self.users["officer"], own), "Security Officer")
