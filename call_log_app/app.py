from flask import Flask, render_template, request, jsonify
from datetime import datetime, timedelta
import random
import csv
import io

app = Flask(__name__)

SUBSCRIBERS = {
    "+7 (495) 123-45-67": "Иванов А.П.",
    "+7 (495) 234-56-78": "Петрова М.С.",
    "+7 (916) 345-67-89": "Сидоров К.В.",
    "+7 (916) 456-78-90": "Козлова Е.Н.",
    "+7 (926) 567-89-01": "Новиков Д.А.",
    "+7 (926) 678-90-12": "Морозова О.И.",
    "+7 (903) 789-01-23": "Волков С.Р.",
    "+7 (903) 890-12-34": "Лебедева Т.Г.",
    "+7 (499) 901-23-45": "Соколов М.К.",
    "+7 (499) 012-34-56": "Попова Ю.В.",
}
NUMBERS = list(SUBSCRIBERS.keys())

CALL_TYPES = ["Входящий", "Исходящий", "Пропущенный"]
CALL_TYPE_WEIGHTS = [40, 45, 15]

def make_calls():
    calls = []
    base = datetime(2025, 1, 1, 8, 0, 0)
    call_id = 1
    t = base
    while t < datetime(2025, 6, 1):
        n = random.randint(0, 8)
        for _ in range(n):
            caller = random.choice(NUMBERS)
            receiver = random.choice([x for x in NUMBERS if x != caller])
            ctype = random.choices(CALL_TYPES, weights=CALL_TYPE_WEIGHTS)[0]
            dur = 0 if ctype == "Пропущенный" else random.randint(10, 3600)
            hour_offset = random.randint(0, 9 * 3600)
            call_time = t + timedelta(seconds=hour_offset)
            calls.append({
                "id": call_id,
                "datetime": call_time,
                "caller": caller,
                "caller_name": SUBSCRIBERS[caller],
                "receiver": receiver,
                "receiver_name": SUBSCRIBERS[receiver],
                "type": ctype,
                "duration": dur,
                "duration_str": fmt_dur(dur),
            })
            call_id += 1
        t += timedelta(days=1)
    calls.sort(key=lambda x: x["datetime"])
    return calls

def fmt_dur(seconds):
    if seconds == 0:
        return "—"
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}ч {m:02d}м {s:02d}с"
    if m:
        return f"{m}м {s:02d}с"
    return f"{s}с"

CALLS = make_calls()

@app.route("/")
def index():
    return render_template("index.html",
                           subscribers=SUBSCRIBERS,
                           numbers=sorted(NUMBERS))

@app.route("/api/calls")
def api_calls():
    date_from = request.args.get("date_from", "")
    date_to   = request.args.get("date_to",   "")
    number    = request.args.get("number",    "").strip()
    call_type = request.args.get("call_type", "").strip()
    page      = int(request.args.get("page", 1))
    per_page  = int(request.args.get("per_page", 25))

    filtered = CALLS

    if date_from:
        try:
            dt_from = datetime.strptime(date_from, "%Y-%m-%d")
            filtered = [c for c in filtered if c["datetime"] >= dt_from]
        except ValueError:
            pass

    if date_to:
        try:
            dt_to = datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)
            filtered = [c for c in filtered if c["datetime"] < dt_to]
        except ValueError:
            pass

    if number:
        filtered = [c for c in filtered
                    if c["caller"] == number or c["receiver"] == number]

    if call_type:
        filtered = [c for c in filtered if c["type"] == call_type]

    total = len(filtered)
    total_dur = sum(c["duration"] for c in filtered)

    stats = {
        "total": total,
        "incoming": sum(1 for c in filtered if c["type"] == "Входящий"),
        "outgoing": sum(1 for c in filtered if c["type"] == "Исходящий"),
        "missed":   sum(1 for c in filtered if c["type"] == "Пропущенный"),
        "total_duration": fmt_dur(total_dur),
    }

    start = (page - 1) * per_page
    page_data = filtered[start:start + per_page]

    rows = []
    for c in page_data:
        rows.append({
            "id":            c["id"],
            "datetime":      c["datetime"].strftime("%d.%m.%Y %H:%M:%S"),
            "caller":        c["caller"],
            "caller_name":   c["caller_name"],
            "receiver":      c["receiver"],
            "receiver_name": c["receiver_name"],
            "type":          c["type"],
            "duration":      c["duration_str"],
        })

    return jsonify({
        "rows":       rows,
        "total":      total,
        "page":       page,
        "per_page":   per_page,
        "total_pages": max(1, (total + per_page - 1) // per_page),
        "stats":      stats,
    })

@app.route("/api/export")
def api_export():
    date_from = request.args.get("date_from", "")
    date_to   = request.args.get("date_to",   "")
    number    = request.args.get("number",    "").strip()
    call_type = request.args.get("call_type", "").strip()

    filtered = CALLS
    if date_from:
        try:
            dt_from = datetime.strptime(date_from, "%Y-%m-%d")
            filtered = [c for c in filtered if c["datetime"] >= dt_from]
        except ValueError: pass
    if date_to:
        try:
            dt_to = datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)
            filtered = [c for c in filtered if c["datetime"] < dt_to]
        except ValueError: pass
    if number:
        filtered = [c for c in filtered if c["caller"] == number or c["receiver"] == number]
    if call_type:
        filtered = [c for c in filtered if c["type"] == call_type]

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["№", "Дата и время", "Звонящий", "Имя звонящего",
                     "Принимающий", "Имя принимающего", "Тип", "Длительность"])
    for c in filtered:
        writer.writerow([
            c["id"],
            c["datetime"].strftime("%d.%m.%Y %H:%M:%S"),
            c["caller"], c["caller_name"],
            c["receiver"], c["receiver_name"],
            c["type"], c["duration_str"],
        ])

    from flask import Response
    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=call_log.csv"}
    )

if __name__ == "__main__":
    print(f"Загружено {len(CALLS)} записей журнала звонков")
    app.run(debug=True, port=5050)
