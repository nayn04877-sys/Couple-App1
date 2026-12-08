from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AppUsageRecord, Device, MonitoringRecord, User

PERIOD_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}


def period_range(period: str, reference: Optional[date] = None) -> Tuple[date, date]:
    days = PERIOD_DAYS.get(period, 7)
    end = reference or datetime.now(timezone.utc).date()
    start = end - timedelta(days=days - 1)
    return start, end


def build_summary(db: Session, *, user: User, period: str, detailed: bool) -> Dict:
    start, end = period_range(period)
    start_dt = datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)

    usage_rows = db.execute(
        select(
            AppUsageRecord.usage_date,
            func.sum(AppUsageRecord.usage_seconds),
        )
        .where(
            AppUsageRecord.user_id == user.id,
            AppUsageRecord.usage_date >= start,
            AppUsageRecord.usage_date <= end,
        )
        .group_by(AppUsageRecord.usage_date)
        .order_by(AppUsageRecord.usage_date)
    ).all()
    daily = [{"date": row[0].isoformat(), "seconds": int(row[1] or 0)} for row in usage_rows]
    total_seconds = sum(item["seconds"] for item in daily)

    top_rows = db.execute(
        select(
            AppUsageRecord.package_name,
            AppUsageRecord.app_label,
            func.sum(AppUsageRecord.usage_seconds).label("total"),
        )
        .where(
            AppUsageRecord.user_id == user.id,
            AppUsageRecord.usage_date >= start,
            AppUsageRecord.usage_date <= end,
        )
        .group_by(AppUsageRecord.package_name, AppUsageRecord.app_label)
        .order_by(func.sum(AppUsageRecord.usage_seconds).desc())
        .limit(10 if detailed else 5)
    ).all()
    top_apps = [
        {"package_name": row[0], "label": row[1] or row[0], "seconds": int(row[2] or 0)}
        for row in top_rows
    ]

    device_ids = [d.id for d in db.scalars(select(Device).where(Device.user_id == user.id)).all()]
    battery_avg = battery_min = low_events = 0
    points = 0
    online_minutes = 0
    if device_ids:
        battery_avg_value, battery_min_value = db.execute(
            select(func.avg(MonitoringRecord.battery_percent), func.min(MonitoringRecord.battery_percent))
            .where(
                MonitoringRecord.device_id.in_(device_ids),
                MonitoringRecord.battery_percent.isnot(None),
                MonitoringRecord.recorded_at >= start_dt,
            )
        ).one()
        battery_avg = float(battery_avg_value) if battery_avg_value is not None else 0
        battery_min = int(battery_min_value) if battery_min_value is not None else 0
        low_events = int(
            db.scalar(
                select(func.count(MonitoringRecord.id)).where(
                    MonitoringRecord.device_id.in_(device_ids),
                    MonitoringRecord.battery_percent.isnot(None),
                    MonitoringRecord.battery_percent <= 20,
                    MonitoringRecord.recorded_at >= start_dt,
                )
            )
            or 0
        )
        points = int(
            db.scalar(
                select(func.count(MonitoringRecord.id)).where(
                    MonitoringRecord.device_id.in_(device_ids),
                    MonitoringRecord.recorded_at >= start_dt,
                )
            )
            or 0
        )
        online_minutes = points * 15  # sync cadence approximation, recorded server-side

    return {
        "period": period,
        "start": start,
        "end": end,
        "screen_time_seconds": total_seconds,
        "daily_screen_time": daily,
        "top_apps": top_apps,
        "battery_average": round(battery_avg, 1) if points else None,
        "battery_min": battery_min if points else None,
        "battery_low_events": low_events,
        "device_online_minutes": online_minutes,
        "monitoring_points": points,
        "generated_at": datetime.now(timezone.utc),
        "limited": not detailed,
    }


def summary_to_csv(summary: Dict) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ForgeLab Couple & Family Monitoring System"])
    writer.writerow(["Report period", summary["period"]])
    writer.writerow(["Range", summary["start"].isoformat(), summary["end"].isoformat()])
    writer.writerow(["Screen time (seconds)", summary["screen_time_seconds"]])
    writer.writerow(["Battery average", summary["battery_average"]])
    writer.writerow(["Battery minimum", summary["battery_min"]])
    writer.writerow(["Low battery events", summary["battery_low_events"]])
    writer.writerow([])
    writer.writerow(["Date", "Screen time (seconds)"])
    for entry in summary["daily_screen_time"]:
        writer.writerow([entry["date"], entry["seconds"]])
    writer.writerow([])
    writer.writerow(["Application", "Package", "Seconds"])
    for entry in summary["top_apps"]:
        writer.writerow([entry["label"], entry["package_name"], entry["seconds"]])
    return buffer.getvalue()


def summary_to_pdf(summary: Dict) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 60
    pdf.setTitle("ForgeLab Activity Report")
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(50, y, "ForgeLab Couple & Family Monitoring")
    y -= 22
    pdf.setFont("Helvetica", 10)
    pdf.drawString(50, y, "Powered by ForgeLab Team - @RED_M00N_LIG4T")
    y -= 28
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(50, y, f"{summary['period'].title()} report")
    y -= 18
    pdf.setFont("Helvetica", 10)
    lines = [
        f"Range: {summary['start']} to {summary['end']}",
        f"Total screen time: {summary['screen_time_seconds']} seconds",
        f"Battery average: {summary['battery_average']}",
        f"Battery minimum: {summary['battery_min']}",
        f"Low battery events: {summary['battery_low_events']}",
        f"Monitoring points: {summary['monitoring_points']}",
        f"Generated: {summary['generated_at'].isoformat()}",
    ]
    for line in lines:
        pdf.drawString(50, y, line)
        y -= 16
    y -= 10
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(50, y, "Top applications")
    y -= 16
    pdf.setFont("Helvetica", 10)
    for app in summary["top_apps"]:
        pdf.drawString(50, y, f"{app['label'][:60]} - {app['seconds']} s")
        y -= 14
        if y < 60:
            pdf.showPage()
            y = height - 60
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
