import io
import json

from conftest import FakeLLM, call

from vision import files, llm


def _docx_bytes():
    import docx
    d = docx.Document()
    d.add_paragraph("Mietvertrag Wohnung Zürich")
    d.add_paragraph("Monatsmiete: CHF 1850.–, Kündigungsfrist 3 Monate")
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def _xlsx_bytes():
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Budget"
    ws.append(["Posten", "CHF"])
    ws.append(["Miete", 1850])
    ws.append(["Handy", 35])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _pdf_bytes():
    # minimales PDF mit Text (ohne Zusatzpaket erzeugt)
    content = b"BT /F1 18 Tf 72 720 Td (Rechnung Nr. 4711 Betrag 99 CHF) Tj ET"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)
    return out


def test_extract_formats():
    for name, data, expect in [("vertrag.docx", _docx_bytes(), "CHF 1850"),
                               ("budget.xlsx", _xlsx_bytes(), "Miete | 1850"),
                               ("rechnung.pdf", _pdf_bytes(), "Rechnung Nr. 4711"),
                               ("notiz.txt", "Grüezi mitenand".encode("cp1252"), "Grüezi"),
                               ("app.py", b"print('hallo')", "print('hallo')")]:
        meta = files.save(name, data)
        assert expect in files.extract_text(files.find(meta["id"])), name
    meta = files.save("../../evil name?.exe", b"x")
    assert "/" not in meta["name"] and files.find(meta["id"]).parent == files.uploads_dir()
    assert files.find("../etc") is None


async def test_agent_reads_file_and_can_attach(fake_llm, monkeypatch):
    from vision.agent import Agent
    meta = files.save("budget.xlsx", _xlsx_bytes())
    f = fake_llm({"content": "Deine Fixkosten sind CHF 1885."})
    evs = [e async for e in Agent().run(None, "Was kosten meine Fixkosten?", files=[meta["id"]])]
    sent = f.calls[0]["messages"][-1]["content"]
    assert '<datei name="budget.xlsx">' in sent and "Handy | 35" in sent and meta["id"] in sent
    assert f.calls[0]["tier"] == "smart"
    assert any(e["type"] == "files" for e in evs)
    # Pfad der hochgeladenen Datei ist für Werkzeuge (z. B. Mail-Anhang) freigegeben
    from vision.tools.builtin import _safe_path
    assert _safe_path(str(files.find(meta["id"]))).exists()


def test_upload_endpoint_and_history(monkeypatch):
    from fastapi.testclient import TestClient

    from vision.server import app
    monkeypatch.setattr(llm, "stream_chat", FakeLLM([{"content": "Rechnung über 99 CHF."}]))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        up = c.post("/api/upload", files={"file": ("rechnung.pdf", _pdf_bytes(), "application/pdf")}).json()
        assert up["name"] == "rechnung.pdf" and "path" not in up
        r = c.post("/api/chat", json={"message": "Worum geht es?", "files": [up["id"]]})
        evs = [json.loads(x[5:]) for x in r.text.splitlines() if x.startswith("data:")]
        cid = evs[0]["id"]
        hist = c.get(f"/api/conversations/{cid}").json()["messages"]
        assert hist[0]["content"] == "Worum geht es?\n\n📎 rechnung.pdf"   # Dateiinhalt nicht im Verlauf angezeigt


_ = call
