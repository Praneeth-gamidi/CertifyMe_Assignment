import re
import secrets
from datetime import datetime, timedelta

from flask import Blueprint, request, jsonify, session
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

from models import db, Admin, Opportunity

bp = Blueprint('main', __name__)

VALID_CATEGORIES = {'technology', 'business', 'design', 'marketing', 'data', 'other'}

# In-memory store for reset tokens: {token: (admin_id, expiry)}
reset_tokens = {}


def valid_email(email):
    return re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', email) is not None


# ── Auth ──────────────────────────────────────────────────────────────────────

@bp.route('/api/signup', methods=['POST'])
def signup():
    data = request.get_json() or {}
    full_name = (data.get('full_name') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    confirm = data.get('confirm_password') or ''

    if not all([full_name, email, password, confirm]):
        return jsonify({'error': 'All fields are required'}), 400
    if not valid_email(email):
        return jsonify({'error': 'Invalid email address'}), 400
    if len(password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400
    if password != confirm:
        return jsonify({'error': 'Passwords do not match'}), 400
    if Admin.query.filter_by(email=email).first():
        return jsonify({'error': 'Email already registered'}), 409

    admin = Admin(
        full_name=full_name,
        email=email,
        password_hash=generate_password_hash(password)
    )
    db.session.add(admin)
    db.session.commit()
    return jsonify({'message': 'Account created successfully'}), 201


@bp.route('/api/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    remember = bool(data.get('remember_me', False))

    admin = Admin.query.filter_by(email=email).first()
    if not admin or not check_password_hash(admin.password_hash, password):
        return jsonify({'error': 'Invalid email or password'}), 401

    login_user(admin, remember=remember)
    return jsonify({'message': 'Login successful', 'full_name': admin.full_name, 'email': admin.email}), 200


@bp.route('/api/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    return jsonify({'message': 'Logged out successfully'}), 200


@bp.route('/api/forgot-password', methods=['POST'])
def forgot_password():
    data = request.get_json() or {}
    email = (data.get('email') or '').strip().lower()

    # Always return success to prevent email enumeration
    admin = Admin.query.filter_by(email=email).first()
    if admin:
        token = secrets.token_urlsafe(32)
        reset_tokens[token] = (admin.id, datetime.utcnow() + timedelta(hours=1))
        print(f'[PASSWORD RESET] Link for {email}: http://localhost:5000/reset-password?token={token}')

    return jsonify({'message': 'If that email is registered, a reset link has been sent'}), 200


@bp.route('/api/reset-password', methods=['POST'])
def reset_password():
    data = request.get_json() or {}
    token = data.get('token') or ''
    new_password = data.get('password') or ''

    entry = reset_tokens.get(token)
    if not entry:
        return jsonify({'error': 'Invalid or expired reset link'}), 400

    admin_id, expiry = entry
    if datetime.utcnow() > expiry:
        del reset_tokens[token]
        return jsonify({'error': 'Reset link has expired'}), 400

    if len(new_password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400

    admin = Admin.query.get(admin_id)
    admin.password_hash = generate_password_hash(new_password)
    db.session.commit()
    del reset_tokens[token]
    return jsonify({'message': 'Password reset successfully'}), 200


# ── Opportunities ─────────────────────────────────────────────────────────────

@bp.route('/api/opportunities', methods=['GET'])
@login_required
def get_opportunities():
    ops = Opportunity.query.filter_by(admin_id=current_user.id).all()
    return jsonify({'status': 'success', 'data': [o.to_dict() for o in ops]}), 200


@bp.route('/api/opportunities', methods=['POST'])
@login_required
def create_opportunity():
    data = request.get_json() or {}
    name = (data.get('name') or '').strip()
    duration = (data.get('duration') or '').strip()
    start_date = (data.get('start_date') or '').strip()
    description = (data.get('description') or '').strip()
    skills = (data.get('skills') or '').strip()
    category = (data.get('category') or '').strip().lower()
    future_opp = (data.get('future_opportunities') or '').strip()
    max_applicants = data.get('max_applicants')

    if not all([name, duration, start_date, description, skills, category, future_opp]):
        return jsonify({'error': 'All required fields must be filled'}), 400
    if category not in VALID_CATEGORIES:
        return jsonify({'error': f'Invalid category. Must be one of: {", ".join(VALID_CATEGORIES)}'}), 400

    opp = Opportunity(
        name=name,
        duration=duration,
        start_date=start_date,
        description=description,
        skills=skills,
        category=category,
        future_opportunities=future_opp,
        max_applicants=int(max_applicants) if max_applicants else None,
        admin_id=current_user.id
    )
    db.session.add(opp)
    db.session.commit()
    return jsonify({'status': 'success', 'data': opp.to_dict()}), 201


@bp.route('/api/opportunities/<int:opp_id>', methods=['GET'])
@login_required
def get_opportunity(opp_id):
    opp = Opportunity.query.filter_by(id=opp_id, admin_id=current_user.id).first_or_404()
    return jsonify({'status': 'success', 'data': opp.to_dict()}), 200


@bp.route('/api/opportunities/<int:opp_id>', methods=['PUT'])
@login_required
def update_opportunity(opp_id):
    opp = Opportunity.query.filter_by(id=opp_id, admin_id=current_user.id).first_or_404()
    data = request.get_json() or {}

    opp.name = (data.get('name') or opp.name).strip()
    opp.duration = (data.get('duration') or opp.duration).strip()
    opp.start_date = (data.get('start_date') or opp.start_date).strip()
    opp.description = (data.get('description') or opp.description).strip()
    opp.skills = (data.get('skills') or opp.skills).strip()
    category = (data.get('category') or opp.category).strip().lower()
    if category not in VALID_CATEGORIES:
        return jsonify({'error': 'Invalid category'}), 400
    opp.category = category
    opp.future_opportunities = (data.get('future_opportunities') or opp.future_opportunities).strip()
    if data.get('max_applicants') is not None:
        opp.max_applicants = int(data['max_applicants']) if data['max_applicants'] else None

    db.session.commit()
    return jsonify({'status': 'success', 'data': opp.to_dict()}), 200


@bp.route('/api/opportunities/<int:opp_id>', methods=['DELETE'])
@login_required
def delete_opportunity(opp_id):
    opp = Opportunity.query.filter_by(id=opp_id, admin_id=current_user.id).first_or_404()
    db.session.delete(opp)
    db.session.commit()
    return jsonify({'status': 'success', 'message': 'Opportunity deleted'}), 200
