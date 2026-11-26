from sqlalchemy import select

from ..models import Conversation, Document, Preference
from ..schemas import Settings


class Repository:
    def __init__(self, session):
        self.session = session

    def documents(self):
        return self.session.scalars(select(Document).order_by(Document.uploaded_at.desc())).all()

    def conversations(self):
        return self.session.scalars(select(Conversation).order_by(Conversation.created_at.desc())).all()

    def settings(self):
        row = self.session.get(Preference, 1)
        return Settings.model_validate(row.settings) if row else Settings()

    def save_settings(self, value):
        self.session.merge(Preference(id=1, settings=value.model_dump()))
        self.session.commit()
