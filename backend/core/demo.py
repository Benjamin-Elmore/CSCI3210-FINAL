"""The seeded demo world. Fictional projects, people and documents; invented L0-L3 labels only."""

from core.models import Clearance, DocStatus, DocType, Role, Team

SW, EE, ME = Team.Discipline.SOFTWARE, Team.Discipline.ELECTRICAL, Team.Discipline.MECHANICAL

# username: (password, role, clearance, projects read into, teams as "CODE-DISCIPLINE")
USERS = {
    "officer": ("Demo-Officer-1", Role.SECURITY_OFFICER, Clearance.L3, [], []),
    "lead_wrn": ("Demo-Lead-1", Role.LEAD, Clearance.L3, ["WRN"], []),
    "lead_bsl": ("Demo-Lead-2", Role.LEAD, Clearance.L3, ["BSL"], []),
    "eng_sw": ("Demo-Eng-2", Role.ENGINEER, Clearance.L2, ["WRN"], ["WRN-SW", "BSL-SW"]),
    "eng_ee": ("Demo-Eng-1", Role.ENGINEER, Clearance.L1, ["WRN", "BSL"], ["WRN-EE", "BSL-EE"]),
    "newhire": ("Demo-New-0", Role.ENGINEER, Clearance.L0, [], []),
}

# Demo passwords only work while DEBUG is on (login refuses them otherwise).
DEMO_PASSWORDS = {password for password, *_ in USERS.values()}

# (user, project, requested by): open requests for the Security Officer to act on.
PENDING_READ_INS = [("eng_sw", "BSL", "lead_bsl"), ("newhire", "WRN", "lead_wrn")]

# code: (name, description, {section: granted disciplines})
PROJECTS = {
    "WRN": (
        "Wren",
        "Fictional fixed-wing survey drone.",
        {"Flight Software": [SW], "Power & Avionics": [EE], "Airframe": [ME], "Integration": [SW, EE, ME]},
    ),
    "BSL": (
        "Basalt",
        "Fictional lunar rover.",
        {"Autonomy": [SW], "Power Distribution": [EE], "Chassis & Mobility": [ME], "Integration": [SW, EE, ME]},
    ),
}

L0, L1, L2, L3 = Clearance.L0, Clearance.L1, Clearance.L2, Clearance.L3
SPEC, ICD, TR, DR = DocType.SPEC, DocType.ICD, DocType.TEST_REPORT, DocType.DESIGN_REVIEW
DRAFT, REVIEW, RELEASED = DocStatus.DRAFT, DocStatus.REVIEW, DocStatus.RELEASED

# (project, section, title, type, classification, status, author)
DOCUMENTS = [
    ("WRN", "Flight Software", "Flight Control Loop Requirements", SPEC, L1, RELEASED, "eng_sw"),
    ("WRN", "Flight Software", "Waypoint Planner Design Review", DR, L2, REVIEW, "eng_sw"),
    ("WRN", "Flight Software", "Autopilot Fault Handling Spec", SPEC, L3, DRAFT, "lead_wrn"),
    ("WRN", "Power & Avionics", "Battery Management Board Spec", SPEC, L1, RELEASED, "eng_ee"),
    ("WRN", "Power & Avionics", "Avionics Bay EMI Test Report", TR, L2, RELEASED, "lead_wrn"),
    ("WRN", "Power & Avionics", "Power Rail Margin Design Review", DR, L3, REVIEW, "lead_wrn"),
    ("WRN", "Airframe", "Wing Spar Load Test Report", TR, L1, RELEASED, "lead_wrn"),
    ("WRN", "Airframe", "Folding Arm Hinge Spec", SPEC, L2, DRAFT, "lead_wrn"),
    ("WRN", "Airframe", "Airframe Mass Budget Review", DR, L0, RELEASED, "lead_wrn"),
    ("WRN", "Integration", "Wren Public Fact Sheet", SPEC, L0, RELEASED, "lead_wrn"),
    ("WRN", "Integration", "Flight Computer to ESC ICD", ICD, L2, RELEASED, "eng_sw"),
    ("WRN", "Integration", "Payload Bay Interface ICD", ICD, L1, REVIEW, "eng_ee"),
    ("BSL", "Autonomy", "Hazard Detection Software Spec", SPEC, L2, RELEASED, "lead_bsl"),
    ("BSL", "Autonomy", "Path Planner Simulation Test Report", TR, L1, RELEASED, "lead_bsl"),
    ("BSL", "Autonomy", "Autonomy Mode Design Review", DR, L3, DRAFT, "lead_bsl"),
    ("BSL", "Power Distribution", "Solar Array Regulator Spec", SPEC, L2, REVIEW, "lead_bsl"),
    ("BSL", "Power Distribution", "Thermal Vacuum Power Test Report", TR, L3, RELEASED, "lead_bsl"),
    ("BSL", "Power Distribution", "Harness Routing Design Review", DR, L1, DRAFT, "eng_ee"),
    ("BSL", "Chassis & Mobility", "Wheel Module Spec", SPEC, L1, RELEASED, "lead_bsl"),
    ("BSL", "Chassis & Mobility", "Rocker Suspension Drop Test Report", TR, L2, RELEASED, "lead_bsl"),
    ("BSL", "Chassis & Mobility", "Chassis Thermal Design Review", DR, L2, REVIEW, "lead_bsl"),
    ("BSL", "Integration", "Basalt Public Overview", SPEC, L0, RELEASED, "lead_bsl"),
    ("BSL", "Integration", "Motor Controller to Autonomy ICD", ICD, L2, RELEASED, "lead_bsl"),
    ("BSL", "Integration", "Science Payload ICD", ICD, L3, REVIEW, "lead_bsl"),
]

CHANGE_NOTES = ["Initial draft", "Incorporated review comments", "Updated margins after test"]


def body_for(title, section, revision):
    return (
        f"# {title}\n\n"
        f"Owning section: **{section}**. Revision {revision}. Fictional content for demonstration only.\n\n"
        "## Scope\n\n"
        "- Purpose and boundaries of this document\n"
        "- Interfaces touched, listed in the table below\n\n"
        "## Parameters\n\n"
        "| Parameter | Value | Margin |\n"
        "|---|---|---|\n"
        f"| Nominal | {10 * revision} | {5 + revision}% |\n"
        f"| Limit | {12 * revision} | {2 + revision}% |\n\n"
        "## Notes\n\n"
        f"Values change between revisions so that revision history shows a visible difference (r{revision}).\n"
    )
