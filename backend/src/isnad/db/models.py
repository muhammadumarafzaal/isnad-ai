"""Relational schema: the single source of truth for hadith text and grades.

The LLM never produces hadith text; the API hydrates answers from these tables by id.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Collection(Base):
    __tablename__ = "collections"

    slug: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    hadith_count: Mapped[int] = mapped_column(default=0)
    chapters: Mapped[list[Chapter]] = relationship(back_populates="collection")


class Chapter(Base):
    __tablename__ = "chapters"

    book: Mapped[str] = mapped_column(ForeignKey("collections.slug"), primary_key=True)
    chapter_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    title_en: Mapped[str | None] = mapped_column(Text)
    title_ar: Mapped[str | None] = mapped_column(Text)
    collection: Mapped[Collection] = relationship(back_populates="chapters")


class Hadith(Base):
    __tablename__ = "hadith"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)  # e.g. "bukhari:1"
    book: Mapped[str] = mapped_column(ForeignKey("collections.slug"), index=True)
    hadith_number: Mapped[str] = mapped_column(String(16))
    arabic_number: Mapped[str | None] = mapped_column(String(16))
    chapter_id: Mapped[str | None] = mapped_column(String(16))
    in_book_ref: Mapped[dict | None] = mapped_column(JSON)
    text_ar: Mapped[str] = mapped_column(Text)
    text_ar_plain: Mapped[str] = mapped_column(Text)
    text_en: Mapped[str] = mapped_column(Text)
    text_ur: Mapped[str] = mapped_column(Text)
    # Roman Urdu is machine-transliterated on demand and cached here (labelled in the UI).
    text_roman_ur: Mapped[str | None] = mapped_column(Text)
    narrator: Mapped[str | None] = mapped_column(String(128), index=True)
    grade: Mapped[str] = mapped_column(String(16), index=True)  # canonical consensus
    sunnah_url: Mapped[str] = mapped_column(String(128))
    grades: Mapped[list[HadithGrade]] = relationship(back_populates="hadith", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_hadith_book_number", "book", "hadith_number", unique=True),)


class HadithGrade(Base):
    """One scholar's verdict on one hadith. The raw wording is preserved verbatim."""

    __tablename__ = "hadith_grades"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    hadith_id: Mapped[str] = mapped_column(ForeignKey("hadith.id", ondelete="CASCADE"), index=True)
    grader: Mapped[str] = mapped_column(String(96), index=True)
    raw: Mapped[str] = mapped_column(String(128))
    grade: Mapped[str] = mapped_column(String(16))
    flags: Mapped[list[str]] = mapped_column(JSON, default=list)
    hadith: Mapped[Hadith] = relationship(back_populates="grades")


class IngestRun(Base):
    """Data lineage: which pipeline version loaded what, and when."""

    __tablename__ = "ingest_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(64))
    hadith_count: Mapped[int]
    report: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------- users, auth, product data ----------------
class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # uuid4
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str | None] = mapped_column(String(255))  # null for Google-only accounts
    provider: Mapped[str] = mapped_column(String(16), default="password")  # password | google
    role: Mapped[str] = mapped_column(String(16), default="user")  # user | admin
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RefreshToken(Base):
    """Rotating refresh tokens, stored hashed. Reuse of a revoked token revokes the whole family."""

    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family: Mapped[str] = mapped_column(String(36), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # == LangGraph thread_id
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())


class Bookmark(Base):
    __tablename__ = "bookmarks"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    hadith_id: Mapped[str] = mapped_column(ForeignKey("hadith.id", ondelete="CASCADE"), primary_key=True)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
