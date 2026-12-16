"""Run with Python and ReportLab to regenerate the A4 service brief."""
from pathlib import Path
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

W, H = A4
c = Canvas(str(Path(__file__).with_name("one-pager.pdf")), pagesize=A4)
c.setTitle("VPN session review | Testing a network access policy")
navy, ink, muted = "#102C3C", "#132F40", "#375565"
teal, mint, white = "#007469", "#72E5C8", "#FFFFFF"
L, R = 35, W - 35


def box(x, y, w, h, color):
    c.setFillColor(HexColor(color))
    c.rect(x, H - y - h, w, h, fill=1, stroke=0)


def text(x, y, line, size=11, color=ink, bold=False, align=0, limit=R):
    font = "Helvetica-Bold" if bold else "Helvetica"
    width = c.stringWidth(line, font, size)
    x -= width * align
    assert x >= L - 1 and x + width <= limit + 1, (line, x + width - limit)
    c.setFillColor(HexColor(color))
    c.setFont(font, size)
    c.drawString(x, H - y, line)


def section(y, number, title):
    text(L, y, number, 11, teal, True)
    text(L + 24, y, title, 17, ink, True)


box(0, 0, W, 147, navy)
text(L, 29, "MLOPS   /   NETWORK ACCESS POLICY", 9.5, mint, True)
text(R, 29, "LOCAL SIMULATION", 9.5, mint, True, 1)
text(L, 73, "VPN session review", 35, white, True)
text(L, 102, "What would a VPN ban cost legitimate users?", 16, white, True)
text(L, 125, "A strict rule can interrupt ordinary work. A permissive one can let prohibited VPN sessions through.", 11.5, white)

section(178, "01", "When to use the service")
text(L, 200, "Corporate network teams and internet providers can test a no-VPN policy before changing gateway rules.")
text(L, 216, "Replay labeled connections to estimate disruption, inspect mistakes and compare model versions on the")
text(L, 232, "same sessions. The service runs locally in Docker Compose and never intercepts live traffic.")

section(268, "02", "From a recorded connection to a decision")
stages = [("Streamlit", "Select sessions"), ("FastAPI", "Submit IDs"), ("Kafka", "Queue requests"),
          ("CatBoost", "Score each flow"), ("PostgreSQL", "Log decisions")]
step = (R - L + 16) / 5
for i, (name, detail) in enumerate(stages):
    x = L + step * i
    mid = x + (step - 16) / 2
    box(x, 284, step - 16, 46, teal if i == 3 else navy)
    text(mid, 303, name, 11.5, white, True, .5)
    text(mid, 319, detail, 9.5, white, False, .5)
    if i:
        text(x - 8, 311, ">", 12, teal, True, .5)

for y, name, first, second in [
    (351, "Score", "A worker reads 128 features from a recorded flow and estimates its VPN probability.",
     "It returns BLOCK at or above the validation threshold and ALLOW below it."),
    (392, "Review", "The UI shows each decision, score, threshold and model version. Airflow refreshes",
     "hourly summaries every five minutes. Grafana displays trends alongside worker health."),
    (433, "Update", "Airflow can retrain on demand. The worker loads a new model between sessions",
     "if validation ROC AUC holds or improves and the replay data stays unchanged."),
]:
    text(L, y, name, 11.5, teal, True)
    text(L + 74, y, first)
    text(L + 74, y + 15, second)

section(486, "03", "How to interpret the metrics")
text(L, 508, "Compare versions on the same labeled traffic. Lowering the threshold can catch more VPN sessions")
text(L, 523, "while blocking more ordinary connections. Read recall and false positives together.")
box(L, 537, R - L, 23, "#E5F3F0")
for x, title in [(L+7, "METRIC"), (174, "WHAT IT MEASURES"), (364, "WHAT TO CHECK")]:
    text(x, 553, title, 9, teal, True)
rows = [
    ("VPN recall", "Share of VPN sessions blocked", "How much VPN traffic slips through?"),
    ("False positive rate", "Share of non-VPN sessions blocked", "How often would normal use fail?"),
    ("Block rate", "Share of all sessions blocked", "Did the traffic mix or policy change?"),
    ("Throughput", "Decisions logged per second", "Can the worker sustain the input rate?"),
    ("P95 scoring latency", "95th percentile of scoring time", "Do 95% of scores meet the time limit?"),
]
for i, (name, measure, question) in enumerate(rows):
    y = 578 + 27 * i
    text(L + 7, y, name, 10.5, ink, True, limit=169)
    text(174, y, measure, 10.3, muted, limit=360)
    text(364, y, question, 10.3, muted)
    box(L, y + 9, R - L, .6, "#CCDCDD")
text(L, 715, "The worker reports scoring time to Prometheus. Kafka wait time and database writes are excluded.", 10.5, muted)

box(L, 733, R - L, 60, "#FFF2E9")
box(L, 733, 3, 60, "#AD4123")
text(L+12, 752, "Where the policy falls short", 12, "#A23B1C", True)
text(L+12, 769, "On held-out captures the model caught 93% of VPN sessions but blocked 34% of ordinary sessions.", 10.7)
text(L+12, 784, "Keep blocking in simulation until false positives are acceptable on representative network traffic.", 10.7)
text(L, 818, "Data   /   SFR-M v1   ·   ISCX VPN-nonVPN flow embeddings", 9.5, teal, True)
c.linkURL("https://data.mendeley.com/datasets/wc48j3hn7w/1", (L, H-821, 310, H-806))
text(R, 818, "Paced replay   /   2 decisions per second, peak untested", 9.5, muted, False, 1)
c.save()
