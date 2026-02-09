from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='student') # 'student' or 'mentor'
    is_verified = db.Column(db.Boolean, default=False)

class CareerMoment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    background = db.Column(db.Text, nullable=True)
    urgency = db.Column(db.String(20), default='Normal') # 'Normal' or 'Urgent'
    status = db.Column(db.String(20), default='Open') # 'Open', 'Resolved'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    author = db.relationship('User', backref='moments')
    replies = db.relationship('ExperienceReply', backref='moment', lazy=True)

class ExperienceReply(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    moment_id = db.Column(db.Integer, db.ForeignKey('career_moment.id'), nullable=False)
    mentor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    decision_made = db.Column(db.Text, nullable=False) # "What decision I made"
    content = db.Column(db.Text, nullable=False) # "The Story/Outcome"
    mistake_warning = db.Column(db.Text, nullable=True) # "One mistake/warning"
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    mentor = db.relationship('User', backref='replies')
