from sqlalchemy import create_engine, Column, String
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

engine = create_engine('sqlite:///certificates.db')
Base = declarative_base()

class Certificate(Base):
    __tablename__ = 'certificates'
    student_id = Column(String, primary_key=True)
    student_name = Column(String)
    file_hash = Column(String)
    email = Column(String)
    phone = Column(String)

Base.metadata.create_all(engine)

Session = sessionmaker(bind=engine)
