from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy import LargeBinary
from sqlalchemy.orm import relationship
from .db import Base
from datetime import datetime


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    pages = relationship("Data", back_populates="document", cascade="all, delete-orphan")


class Data(Base):
    __tablename__ = "datas"
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    page_number = Column(Integer, nullable=True)
    customer_name = Column(String, nullable=True)
    consultant_name = Column(String, nullable=True)
    skill = Column(String, nullable=True)
    data = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    document = relationship("Document", back_populates="pages")


class Embedding(Base):
    __tablename__ = "embeddings"
    id = Column(Integer, primary_key=True, index=True)
    data_id = Column(Integer, ForeignKey("datas.id"), nullable=False)
    # store raw bytes of the numpy float32 vector
    vector = Column(LargeBinary, nullable=False)
    dim = Column(Integer, nullable=False)
    # relationship back to Data is not required for minimal queries
