from flask import Flask, render_template, redirect, url_for, flash, request
from flask_login import LoginManager, current_user, login_user, logout_user, login_required
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, User, CareerMoment, ExperienceReply
import os
import sys
from difflib import SequenceMatcher
import jwt
import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'pathseeker-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///pathseeker.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Token Logic
def generate_confirmation_token(email):
    payload = {
        'sub': email,
        'exp': datetime.datetime.utcnow() + datetime.timedelta(days=1)
    }
    return jwt.encode(payload, app.config['SECRET_KEY'], algorithm='HS256')

def confirm_token(token):
    try:
        payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
        return payload['sub']
    except jwt.ExpiredSignatureError:
        return 'Signature expired. Please register again.'
    except jwt.InvalidTokenError:
        return 'Invalid token. Please register again.'

# AI/Helper Logic
def find_similar_moments(current_moment_title, limit=3):
    """Simple offline text similarity to find related past moments."""
    all_moments = CareerMoment.query.filter(CareerMoment.status != 'Open').all() # Prefer resolved ones
    if not all_moments:
        all_moments = CareerMoment.query.all()
        
    scored_moments = []
    for m in all_moments:
        if m.title == current_moment_title: continue # Skip self
        score = SequenceMatcher(None, current_moment_title.lower(), m.title.lower()).ratio()
        if score > 0.3: # Threshold
            scored_moments.append((score, m))
            
    scored_moments.sort(key=lambda x: x[0], reverse=True)
    return [m[1] for m in scored_moments[:limit]]

@app.route('/')
def index():
    # Privacy: Only show moments where user is author OR has replied
    if current_user.is_authenticated:
        # Get moments where user is author
        my_moments = CareerMoment.query.filter_by(author_id=current_user.id).all()
        
        # Get moments where user has replied
        replied_moment_ids = db.session.query(ExperienceReply.moment_id).filter_by(mentor_id=current_user.id).distinct().all()
        replied_moment_ids = [mid[0] for mid in replied_moment_ids]
        replied_moments = CareerMoment.query.filter(CareerMoment.id.in_(replied_moment_ids)).all() if replied_moment_ids else []
        
        # Combine and deduplicate
        moment_ids = set([m.id for m in my_moments] + [m.id for m in replied_moments])
        moments = CareerMoment.query.filter(CareerMoment.id.in_(moment_ids)).order_by(
            CareerMoment.urgency.desc(), 
            CareerMoment.created_at.desc()
        ).all() if moment_ids else []
    else:
        # Anonymous users see nothing (redirect to login)
        moments = []
    
    return render_template('feed.html', moments=moments)

@app.route('/post/new', methods=['GET', 'POST'])
@login_required
def create_moment():
    if not current_user.is_verified:
        flash('Please verify your email to post a moment.', 'warning')
        return redirect(url_for('index'))
        
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        background = request.form.get('background')
        urgency = request.form.get('urgency')
        
        moment = CareerMoment(
            author_id=current_user.id,
            title=title,
            description=description,
            background=background,
            urgency=urgency
        )
        db.session.add(moment)
        db.session.commit()
        
        # Check for similar moments immediately
        similar = find_similar_moments(title)
        if similar:
            flash(f'We found {len(similar)} similar past moments that might help while you wait!', 'info')
            
        return redirect(url_for('view_moment', moment_id=moment.id))
    return render_template('create_moment.html')

@app.route('/post/<int:moment_id>')
@login_required
def view_moment(moment_id):
    moment = CareerMoment.query.get_or_404(moment_id)
    
    # Privacy: Only author or mentors who replied can view
    has_replied = ExperienceReply.query.filter_by(moment_id=moment_id, mentor_id=current_user.id).first()
    if moment.author_id != current_user.id and not has_replied:
        flash('You do not have permission to view this moment.', 'danger')
        return redirect(url_for('index'))
    
    similar_moments = find_similar_moments(moment.title)
    return render_template('post_detail.html', moment=moment, similar_moments=similar_moments)

@app.route('/reply/<int:moment_id>', methods=['POST'])
@login_required
def reply_moment(moment_id):
    if not current_user.is_verified:
        flash('Please verify your email to reply.', 'warning')
        return redirect(url_for('view_moment', moment_id=moment_id))

    content = request.form.get('content')
    decision = request.form.get('decision')
    mistake = request.form.get('mistake')
    
    reply = ExperienceReply(
        moment_id=moment_id,
        mentor_id=current_user.id,
        decision_made=decision,
        content=content,
        mistake_warning=mistake
    )
    db.session.add(reply)
    db.session.commit()
    flash('Thank you for sharing your lived experience.')
    return redirect(url_for('view_moment', moment_id=moment_id))

@app.route('/resolve/<int:moment_id>')
@login_required
def resolve_moment(moment_id):
    moment = CareerMoment.query.get_or_404(moment_id)
    if moment.author_id == current_user.id:
        moment.status = 'Resolved'
        db.session.commit()
        flash('Moment marked as resolved. Hope you found clarity!')
    return redirect(url_for('view_moment', moment_id=moment_id))

# Auth Routes (Reused/Adapted)
@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated: return redirect(url_for('index'))
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        role = request.form.get('role', 'student') 
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered')
            return redirect(url_for('register'))
        
        # AUTO-VERIFY FOR ROBUST MVP
        user = User(name=name, email=email, password=generate_password_hash(password, method='pbkdf2:sha256'), role=role, is_verified=True)
        db.session.add(user)
        db.session.commit()
        
        login_user(user)
        flash('Welcome to Pathseeker! You are now logged in.', 'success')
        return redirect(url_for('dashboard'))
    return render_template('register.html')

# Legacy verification routes removed for clarity/stability

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated: return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Login failed. Please check your email and password.', 'danger')
    return render_template('login.html')

# ROLE-BASED DASHBOARD ROUTING
@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'mentor':
        return redirect(url_for('mentor_dashboard'))
    else:
        return redirect(url_for('student_dashboard'))

@app.route('/student/dashboard')
@login_required
def student_dashboard():
    # Only show THIS user's moments
    my_moments = CareerMoment.query.filter_by(author_id=current_user.id).order_by(CareerMoment.created_at.desc()).all()
    return render_template('student_dashboard.html', my_moments=my_moments)

@app.route('/mentor/dashboard')
@login_required
def mentor_dashboard():
    # Mentors see ALL OPEN moments to discover new requests
    # Once they reply, the moment will appear in their main feed
    moments = CareerMoment.query.filter(CareerMoment.status != 'Resolved').order_by(
        CareerMoment.urgency.desc(), 
        CareerMoment.created_at.desc()
    ).all()
    return render_template('mentor_dashboard.html', moments=moments)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    # Listen on all interfaces to allow other laptops to connect
    app.run(host='0.0.0.0', port=5000, debug=True)
