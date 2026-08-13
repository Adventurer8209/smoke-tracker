from fastapi import FastAPI, Depends
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session

# === НАСТРОЙКА БАЗЫ ДАННЫХ ===
SQLALCHEMY_DATABASE_URL = "postgresql://neondb_owner:npg_QWvUzp5u1GiX@ep-crimson-water-b16yqdxc-pooler.c-5.eu-central-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
engine = create_engine(SQLALCHEMY_DATABASE_URL) # <-- Убрали старую настройку для SQLite
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# === МОДЕЛИ БАЗЫ ДАННЫХ (Таблицы) ===
class DBView(Base):
    __tablename__ = "views"
    id = Column(Integer, primary_key=True, index=True)
    hypothesis_id = Column(String, index=True)
    source = Column(String, default="direct") # Источник трафика
    timestamp = Column(DateTime, default=datetime.utcnow)

class DBClick(Base):
    __tablename__ = "clicks"
    id = Column(Integer, primary_key=True, index=True)
    hypothesis_id = Column(String, index=True)
    source = Column(String, default="direct") # Источник трафика
    timestamp = Column(DateTime, default=datetime.utcnow)

class DBLead(Base):
    __tablename__ = "leads"
    id = Column(Integer, primary_key=True, index=True)
    hypothesis_id = Column(String, index=True)
    email = Column(String)
    comment = Column(String, nullable=True) # <-- Новое поле
    source = Column(String, default="direct")
    timestamp = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

# === СХЕМЫ ДАННЫХ (Pydantic) ===
class ViewEvent(BaseModel):
    hypothesis_id: str
    source: Optional[str] = "direct"

class ClickEvent(BaseModel):
    hypothesis_id: str
    source: Optional[str] = "direct"

class LeadEvent(BaseModel):
    hypothesis_id: str
    email: EmailStr
    comment: Optional[str] = None # <-- Новое поле
    source: Optional[str] = "direct"

app = FastAPI(title="Smoke-Test Tracker API")
app.mount("/test", StaticFiles(directory="static", html=True), name="static")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# === ЭНДПОИНТЫ ===
@app.post("/track/view")
async def track_view(event: ViewEvent, db: Session = Depends(get_db)):
    db.add(DBView(hypothesis_id=event.hypothesis_id, source=event.source))
    db.commit()
    return {"status": "ok"}

@app.post("/track/click")
async def track_click(event: ClickEvent, db: Session = Depends(get_db)):
    db.add(DBClick(hypothesis_id=event.hypothesis_id, source=event.source))
    db.commit()
    return {"status": "ok"}

@app.post("/track/lead")
async def track_lead(event: LeadEvent, db: Session = Depends(get_db)):
    db.add(DBLead(
        hypothesis_id=event.hypothesis_id, 
        email=event.email, 
        comment=event.comment, # <-- Сохраняем комментарий
        source=event.source
    ))
    db.commit()
    return {"status": "ok"}

@app.get("/api/stats")
def get_stats(db: Session = Depends(get_db)):
    views = db.query(DBView).all()
    clicks = db.query(DBClick).all()
    leads = db.query(DBLead).all()
    
    total_views, total_clicks = len(views), len(clicks)
    ctr = round((total_clicks / total_views * 100), 1) if total_views > 0 else 0
    cr = round((len(leads) / total_clicks * 100), 1) if total_clicks > 0 else 0

    # Группировка по источникам
    sources_data = {}
    for items, key in [(views, 'views'), (clicks, 'clicks'), (leads, 'leads')]:
        for item in items:
            src = item.source or "direct"
            if src not in sources_data:
                sources_data[src] = {"views": 0, "clicks": 0, "leads": 0}
            sources_data[src][key] += 1

    sources_list = []
    for src, data in sources_data.items():
        s_ctr = round((data["clicks"] / data["views"] * 100), 1) if data["views"] > 0 else 0
        s_cr = round((data["leads"] / data["clicks"] * 100), 1) if data["clicks"] > 0 else 0
        sources_list.append({
            "name": src, "views": data["views"], "clicks": data["clicks"], 
            "leads": data["leads"], "ctr": s_ctr, "cr": s_cr
        })

    return {
        "total_views": total_views, "total_clicks": total_clicks, "total_leads": len(leads),
        "ctr": ctr, "conversion": cr, "sources": sources_list,
        "emails": [f"{lead.email} [{lead.source}] - Комментарий: {lead.comment or 'Нет'}" for lead in leads]
    }

# НОВЫЙ ЭНДПОИНТ ДЛЯ ОЧИСТКИ БАЗЫ
@app.delete("/api/stats/clear")
def clear_stats(db: Session = Depends(get_db)):
    db.query(DBView).delete()
    db.query(DBClick).delete()
    db.query(DBLead).delete()
    db.commit()
    return {"status": "ok", "message": "Все данные успешно удалены"}