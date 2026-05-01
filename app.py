from flask import Flask, send_from_directory
from flask_login import LoginManager

from config import Config
from models import db, Admin
from routes import bp

app = Flask(__name__, static_folder='sky', static_url_path='')
app.config.from_object(Config)

db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = None  # API-only; return 401 instead of redirect

@login_manager.unauthorized_handler
def unauthorized():
    from flask import jsonify
    return jsonify({'error': 'Authentication required'}), 401

@login_manager.user_loader
def load_user(user_id):
    return Admin.query.get(int(user_id))

app.register_blueprint(bp)

@app.route('/')
@app.route('/index.html')
def index():
    return send_from_directory('sky', 'admin.html')

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)
