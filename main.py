# =====================================================
# FCC SITE REQUISITION SYSTEM API (BACKEND)
# Backend for Render
# =====================================================
import os
import threading
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pathlib import Path
from datetime import datetime
import pandas as pd
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A2, landscape
from reportlab.lib.styles import getSampleStyleSheet

app = FastAPI()

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True, parents=True)
CSV_FILE = DATA_DIR / "employee_requisitions.csv"
LOCK = threading.Lock()

DEPARTMENTS = [
    "Opebi Site", "Ikoyi Head Office", "Lekki New Office",
    "Parkview Extension", "TA Garden Site", "WAWA Yard",
    "Arizonal Site", "Others"
]

HR_PWD = os.getenv("HR_PWD", "fountainHR2025")
PM_PWD = os.getenv("PM_PWD", "pm2025")
FIN_PWD = os.getenv("FIN_PWD", "finance2025")
VALID_PWDS = [HR_PWD, PM_PWD, FIN_PWD]

LOGO_PATH = "fcc-logo-modified2.png"


def load_df():
    if not CSV_FILE.exists():
        cols = [
            "ID","Date","Department","Position","Reason","Urgency",
            "Amount Requested (NGN)","Phone","Requested By",
            "HR Status","HR Comment","PM Status","PM Comment",
            "Finance Status","Finance Comment","Final Approval"
        ]
        return pd.DataFrame(columns=cols)
    return pd.read_csv(CSV_FILE)


def save_df(df):
    with LOCK:
        df.to_csv(CSV_FILE, index=False)


@app.post("/submit")
async def submit_request(req: dict):
    df = load_df()
    req_id = len(df) + 1
    new = {
        "ID": req_id,
        "Date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "Department": req["department"],
        "Position": req["position"],
        "Reason": req["reason"],
        "Urgency": req["urgency"],
        "Amount Requested (NGN)": req["amount"],
        "Phone": req["phone"],
        "Requested By": req["requested_by"],
        "HR Status": "Pending",
        "HR Comment": "",
        "PM Status": "Pending",
        "PM Comment": "",
        "Finance Status": "Pending",
        "Finance Comment": "",
        "Final Approval": "Pending"
    }

    df = pd.concat([df, pd.DataFrame([new])], ignore_index=True)
    save_df(df)
    return {"message": f"Request #{req_id} submitted successfully."}


@app.get("/view/{password}")
async def view_requests(password: str):
    if password not in VALID_PWDS:
        return JSONResponse({"error": "Invalid password"}, status_code=401)
    df = load_df()
    return df.to_dict(orient="records")


@app.post("/approve")
async def update_approval(data: dict):
    df = load_df()
    req_id = int(data["req_id"])
    pwd = data["password"]

    if req_id not in df["ID"].values:
        return {"error": f"Request ID {req_id} not found."}

    status = data["status"]
    comment = data["comment"]

    if pwd == HR_PWD:
        df.loc[df["ID"] == req_id, ["HR Status","HR Comment"]] = [status, comment]
    elif pwd == PM_PWD:
        df.loc[df["ID"] == req_id, ["PM Status","PM Comment"]] = [status, comment]
    elif pwd == FIN_PWD:
        df.loc[df["ID"] == req_id, ["Finance Status","Finance Comment"]] = [status, comment]
    else:
        return {"error": "Invalid password"}

    row = df.loc[df["ID"] == req_id].iloc[0]
    if "Rejected" in [row["HR Status"], row["PM Status"], row["Finance Status"]]:
        df.loc[df["ID"] == req_id, "Final Approval"] = "Rejected"
    elif all(s == "Approved" for s in [row["HR Status"],row["PM Status"],row["Finance Status"]]):
        df.loc[df["ID"] == req_id, "Final Approval"] = "Approved"
    else:
        df.loc[df["ID"] == req_id, "Final Approval"] = "Pending"

    save_df(df)
    return {"message": f"Request #{req_id} updated successfully."}


@app.get("/report")
async def generate_report(department: str, month: str, year: int, password: str):
    if password not in VALID_PWDS:
        return JSONResponse({"error": "Invalid password"}, status_code=401)

    df = load_df()
    if df.empty:
        return {"error": "No data available"}

    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Month"] = df["Date"].dt.month_name()
    df["Year"] = df["Date"].dt.year

    filt = (df["Month"] == month) & (df["Year"] == year)
    if department != "All Departments":
        filt &= df["Department"].eq(department)

    filtered = df.loc[filt]

    if filtered.empty:
        return {"error": "No records found for this period."}

    pdf_path = DATA_DIR / f"report_{department}_{month}_{year}.pdf"

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(pdf_path), pagesize=landscape(A2))
    story = []

    if Path(LOGO_PATH).exists():
        story.append(Image(LOGO_PATH, width=40, height=40))
        story.append(Spacer(1, 12))

    summary = f"{len(filtered)} requests found."
    story.append(Paragraph(summary, styles["Title"]))
    story.append(Spacer(1, 12))

    table_data = [list(filtered.columns)] + filtered.values.tolist()
    table = Table(table_data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),colors.orange),
        ("GRID",(0,0),(-1,-1),0.5,colors.grey),
        ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),
    ]))

    story.append(table)
    doc.build(story)

    return FileResponse(pdf_path, media_type="application/pdf", filename=pdf_path.name)
