from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle
from reportlab.graphics.shapes import Drawing, Rect, String, Line, Polygon


OUT = "Authentication_File_Encryption_Explanation_v2.pdf"
NAVY = HexColor("#172554")
BLUE = HexColor("#2563EB")
LIGHT_BLUE = HexColor("#DBEAFE")
TEAL = HexColor("#0F766E")
LIGHT_TEAL = HexColor("#CCFBF1")
RED = HexColor("#B91C1C")
LIGHT_RED = HexColor("#FEE2E2")
GRAY = HexColor("#475569")
LIGHT_GRAY = HexColor("#F8FAFC")

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="Title2", parent=styles["Title"], fontName="Helvetica-Bold",
                          fontSize=24, leading=29, alignment=TA_CENTER, textColor=NAVY, spaceAfter=10))
styles.add(ParagraphStyle(name="Heading2Custom", parent=styles["Heading1"], fontName="Helvetica-Bold",
                          fontSize=17, leading=21, textColor=NAVY, spaceAfter=9))
styles.add(ParagraphStyle(name="Sub2", parent=styles["Heading2"], fontName="Helvetica-Bold",
                          fontSize=11, leading=14, textColor=BLUE, spaceBefore=7, spaceAfter=5))
styles.add(ParagraphStyle(name="Body2", parent=styles["BodyText"], fontName="Helvetica",
                          fontSize=9, leading=13, textColor=HexColor("#1E293B")))
styles.add(ParagraphStyle(name="Small2", parent=styles["BodyText"], fontName="Helvetica",
                          fontSize=7.5, leading=10, textColor=GRAY))


def P(text, style="Body2"):
    return Paragraph(text, styles[style])


def title(text):
    return P(text, "Heading2Custom")


def sub(text):
    return P(text, "Sub2")


def bullets(items):
    return [P("&bull; " + item) for item in items]


def make_table(data, widths):
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), NAVY),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTNAME", (0,1), (-1,-1), "Helvetica"),
        ("FONTSIZE", (0,0), (-1,-1), 7.5),
        ("LEADING", (0,0), (-1,-1), 9.5),
        ("GRID", (0,0), (-1,-1), 0.35, HexColor("#CBD5E1")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 5),
        ("RIGHTPADDING", (0,0), (-1,-1), 5),
        ("TOPPADDING", (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
    ]))
    for r in range(2, len(data), 2):
        t.setStyle(TableStyle([("BACKGROUND", (0,r), (-1,r), LIGHT_GRAY)]))
    return t


def box(d, x, y, w, h, lines, fill=LIGHT_BLUE):
    d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=fill, strokeColor=BLUE, strokeWidth=1))
    if isinstance(lines, str):
        lines = [lines]
    start = y + h/2 + (len(lines)-1)*4
    for i, line in enumerate(lines):
        d.add(String(x+w/2, start-i*8, line, fontName="Helvetica-Bold", fontSize=7,
                     fillColor=NAVY, textAnchor="middle"))


def arrow(d, x1, y1, x2, y2, color=GRAY):
    d.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=1.5))
    d.add(Polygon([x2,y2, x2-5,y2+3, x2-5,y2-3], fillColor=color, strokeColor=color))


def header_footer(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, 276*mm, 210*mm, 21*mm, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawString(18*mm, 286*mm, "SecureVault — Authentication and File Cryptography")
    canvas.setStrokeColor(HexColor("#CBD5E1"))
    canvas.line(18*mm, 14*mm, 192*mm, 14*mm)
    canvas.setFillColor(GRAY)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(18*mm, 9*mm, "Technical explanation")
    canvas.drawRightString(192*mm, 9*mm, "Page %d" % doc.page)
    canvas.restoreState()


def upload_diagram():
    d = Drawing(500, 190)
    d.add(String(250, 178, "FILE UPLOAD — ENCRYPTION", fontName="Helvetica-Bold",
                 fontSize=9, fillColor=NAVY, textAnchor="middle"))
    # Main file/content lane
    y = 105
    box(d, 5, y, 70, 45, ["Plaintext", "file"])
    box(d, 105, y, 70, 45, ["SHA-256", "plaintext"])
    box(d, 205, y, 70, 45, ["Fresh random", "DEK 256-bit"], LIGHT_TEAL)
    box(d, 305, y, 70, 45, ["AES-256-GCM", "encrypt file"], LIGHT_TEAL)
    box(d, 405, y, 70, 45, ["Ciphertext", "+ GCM tag"], LIGHT_TEAL)
    arrow(d,75,y+22,104,y+22)
    arrow(d,175,y+22,204,y+22)
    arrow(d,275,y+22,304,y+22)
    arrow(d,375,y+22,404,y+22)
    d.add(String(240, 95, "AAD = file UUID", fontName="Helvetica", fontSize=7.5,
                 fillColor=GRAY, textAnchor="middle"))
    # Key wrapping lane
    box(d, 205, 20, 70, 45, ["Master/KEK", "256-bit"])
    box(d, 305, 20, 70, 45, ["AES-256-GCM", "wrap DEK"], LIGHT_BLUE)
    box(d, 405, 20, 70, 45, ["Wrap nonce", "+ wrapped DEK"], LIGHT_BLUE)
    arrow(d,275,42,304,42)
    arrow(d,375,42,404,42)
    d.add(Line(240,105,240,66,strokeColor=GRAY,strokeWidth=1.2))
    d.add(Polygon([240,66,235,71,245,71],fillColor=GRAY,strokeColor=GRAY))
    d.add(String(440, 90, "-> storage/<UUID>.enc", fontName="Helvetica", fontSize=7,
                 fillColor=GRAY, textAnchor="end"))
    d.add(String(440, 11, "Nonce + envelope -> database", fontName="Helvetica", fontSize=7,
                 fillColor=GRAY, textAnchor="end"))
    return d


def download_diagram():
    d = Drawing(500, 205)
    d.add(String(250, 193, "FILE DOWNLOAD — DECRYPTION AND COMPARISON",
                 fontName="Helvetica-Bold", fontSize=9, fillColor=NAVY, textAnchor="middle"))
    y = 125
    box(d, 5, y, 70, 45, ["Read", "ciphertext"])
    box(d, 85, y, 70, 45, ["Decode nonce", "+ envelope"])
    box(d, 165, y, 70, 45, ["Split wrap nonce", "and wrapped DEK"])
    box(d, 245, y, 70, 45, ["Master/KEK", "unwrap DEK"])
    box(d, 325, y, 70, 45, ["AES-256-GCM", "decrypt file"], LIGHT_TEAL)
    box(d, 405, y, 70, 45, ["GCM valid?", "tag/auth"])
    arrow(d,75,y+22,84,y+22)
    arrow(d,155,y+22,164,y+22)
    arrow(d,235,y+22,244,y+22)
    arrow(d,315,y+22,324,y+22)
    arrow(d,395,y+22,404,y+22)
    d.add(String(250,115,"AAD = file UUID; failure of unwrap or file GCM is DecryptionError",
                 fontName="Helvetica",fontSize=7.5,fillColor=GRAY,textAnchor="middle"))
    # integrity lane
    box(d, 125, 30, 78, 45, ["SHA-256", "decrypted plaintext"], LIGHT_TEAL)
    box(d, 245, 30, 78, 45, ["Constant-time", "compare"], LIGHT_TEAL)
    box(d, 365, 30, 78, 45, ["Checksum match?", "and GCM valid"])
    arrow(d,203,52,244,52)
    arrow(d,323,52,364,52)
    d.add(Line(440,125,440,85,strokeColor=GRAY,strokeWidth=1.2))
    d.add(Line(440,85,164,85,strokeColor=GRAY,strokeWidth=1.2))
    d.add(Line(164,85,164,76,strokeColor=GRAY,strokeWidth=1.2))
    d.add(Polygon([164,76,159,81,169,81],fillColor=GRAY,strokeColor=GRAY))
    d.add(String(440, 108, "No -> reject", fontName="Helvetica-Bold",
                 fontSize=7.5, fillColor=RED, textAnchor="end"))
    d.add(String(440,20,"Yes -> return file",fontName="Helvetica-Bold",
                 fontSize=7.5,fillColor=TEAL,textAnchor="end"))
    return d


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=18*mm, rightMargin=18*mm,
                        topMargin=22*mm, bottomMargin=18*mm,
                        title="Authentication, File Encryption and Decryption")
story = []

story += [Spacer(1,35*mm), P("Authentication and File<br/>Encryption/Decryption", "Title2"),
          P("Revised technical PDF with clear diagrams", "Small2"),
          Spacer(1,15*mm)]
summary = make_table([
    [P("<b>Area</b>"), P("<b>Implemented mechanism</b>")],
    [P("Password storage"), P("Argon2id one-way password hash")],
    [P("Login session"), P("HS256-signed JWT bearer token")],
    [P("File content"), P("AES-256-GCM with fresh per-file 256-bit DEK")],
    [P("DEK protection"), P("AES-256-GCM wrapping by 256-bit master/KEK")],
    [P("Additional integrity"), P("SHA-256 plaintext digest compared after decryption")],
], [45*mm,110*mm])
story += [summary, Spacer(1,5*mm),
          P("The file encryption diagrams below are separated into two lanes and should be read from left to right.", "Small2"),
          PageBreak()]

story += [title("1. Authentication")]
story += [sub("Password registration")]
story += bullets([
    "Registration rejects an existing username or email.",
    "The plaintext password is passed to <font name='Courier'>hash_password()</font>.",
    "<font name='Courier'>argon2.PasswordHasher()</font> generates a random 16-byte salt and Argon2id hash.",
    "Only the encoded hash is stored in <font name='Courier'>users.password_hash</font>."
])
story += [sub("Login and verification")]
story += bullets([
    "The identifier is checked as username or email.",
    "<font name='Courier'>PasswordHasher.verify()</font> extracts parameters/salt from the stored encoded hash.",
    "Mismatch or invalid hash fails authentication.",
    "Inactive/blocked accounts are denied.",
])
story += [sub("Argon2id defaults observed")]
story += [make_table([
    [P("<b>Parameter</b>"), P("<b>Value</b>")],
    [P("Variant"), P("Argon2id")],
    [P("Memory / time / parallelism"), P("65,536 KiB / 3 / 4")],
    [P("Salt / digest"), P("16 bytes / 32 bytes")],
    [P("Argon2 version"), P("19")],
], [75*mm,80*mm])]
story += [P("Stored form: <font name='Courier'>$argon2id$v=19$m=65536,t=3,p=4$&lt;salt&gt;$&lt;digest&gt;</font>", "Small2"),
          sub("JWT session"),
          P("After password verification and account checks, the backend creates an HS256 JWT containing subject/user ID, role, issued-at, expiration and JWT ID. HS256 signs the session token; it is not the password hash."),
          PageBreak()]

story += [title("2. File upload — encryption diagram"), upload_diagram(), Spacer(1,3*mm),
          sub("Upload sequence")]
story += bullets([
    "Validate filename extension and 25 MB maximum.",
    "Compute SHA-256 of plaintext and generate UUID.",
    "Generate fresh random 256-bit DEK and random 12-byte file nonce.",
    "AES-256-GCM encrypt plaintext with DEK, nonce and file UUID as AAD.",
    "Generate random 12-byte wrap nonce and AES-256-GCM-wrap the DEK with the 256-bit master/KEK.",
    "Write ciphertext to <font name='Courier'>storage/&lt;UUID&gt;.enc</font>.",
    "Store file nonce and Base64(wrap nonce + wrapped DEK), plus SHA-256 and metadata, in the database."
])
story += [P("<b>AAD:</b> the UUID string is authenticated and binds data/key wrapping to the file.", "Small2"),
          PageBreak()]

story += [title("3. File download — decryption and comparison"), download_diagram(), Spacer(1,3*mm),
          sub("Download sequence")]
story += bullets([
    "Resolve file and verify owner or <font name='Courier'>can_read</font> permission.",
    "Read ciphertext and database nonce/key envelope.",
    "Base64-decode and validate lengths.",
    "Split wrap nonce and wrapped DEK.",
    "AES-256-GCM unwrap DEK with master/KEK.",
    "AES-256-GCM decrypt file ciphertext with DEK, file nonce and UUID AAD.",
    "Compute SHA-256 of plaintext and constant-time compare with stored digest."
])
story += [make_table([
    [P("<b>Failure</b>"), P("<b>Effect</b>")],
    [P("Missing file"), P("404 and integrity-failure log")],
    [P("Malformed/wrong GCM metadata"), P("DecryptionError; 500 decryption failure")],
    [P("SHA-256 mismatch"), P("500 integrity failure; plaintext not returned")],
], [55*mm,100*mm]), PageBreak()]

story += [title("4. Encryption vs decryption comparison")]
story += [make_table([
    [P("<b>Aspect</b>"), P("<b>Upload/encryption</b>"), P("<b>Download/decryption</b>")],
    [P("Input"), P("Plaintext"), P("Ciphertext + metadata")],
    [P("DEK"), P("Generate fresh random 256-bit"), P("Recover by unwrapping")],
    [P("KEK"), P("Wrap DEK"), P("Unwrap DEK")],
    [P("Nonces"), P("Generate file nonce + wrap nonce"), P("Decode stored nonces")],
    [P("AAD"), P("File UUID"), P("Same file UUID")],
    [P("GCM"), P("Encrypt and produce tag"), P("Decrypt and authenticate")],
    [P("Integrity"), P("Store SHA-256 baseline"), P("Compare decrypted plaintext SHA-256")],
], [35*mm,60*mm,60*mm])]
story += [sub("When is a file considered valid?"),
          P("The file is only returned if authorization succeeds, storage exists, the DEK is successfully unwrapped, AES-GCM authenticates/decrypts the ciphertext, and SHA-256 matches the database baseline."),
          sub("AES-GCM behavior"),
          P("AES-GCM provides encryption and authentication in one operation. Wrong key, nonce, ciphertext or AAD can cause <font name='Courier'>InvalidTag</font>. SHA-256 is an additional plaintext check, not a replacement for GCM authentication."),
          sub("Master-key note"),
          P("The master key must decode to exactly 32 bytes. Production rejects the development placeholder. Changing or losing the master key without a compatible migration/unwrap process makes existing wrapped DEKs undecryptable."),
          sub("Source locations"),
          P("<font name='Courier'>core/security.py</font> — Argon2 and JWT<br/><font name='Courier'>routers/auth.py</font> — registration/login<br/><font name='Courier'>services/encryption.py</font> — AES-GCM<br/><font name='Courier'>routers/files.py</font> — upload/download checks<br/><font name='Courier'>services/integrity.py</font> — SHA-256")]

doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
print(OUT)
