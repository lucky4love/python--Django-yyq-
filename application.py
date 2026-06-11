import os
import enum
from datetime import datetime
from werkzeug.utils import secure_filename
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///fakesteam.db'
app.config['SECRET_KEY'] = 'fresh_minimal_secret_key'


UPLOAD_FOLDER = os.path.join('static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

db = SQLAlchemy(app)


class GameGenre(enum.Enum):
    ACTION_ADVENTURE = "Action-Adventure"
    RPG = "Role-Playing Game (RPG)"
    FPS = "First-Person Shooter (FPS)"
    STRATEGY = "Strategy (RTS/TBS)"
    SIMULATION = "Simulation & Management"
    PUZZLE = "Puzzle"
    MOBA = "Multiplayer Online Battle Arena"
    INDIE = "Indie Showcase"


game_platform = db.Table('game_platform',
                         db.Column('game_id', db.Integer, db.ForeignKey('game.id'), primary_key=True),
                         db.Column('platform_id', db.Integer, db.ForeignKey('platform.id'), primary_key=True)
                         )


class Developer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    games = db.relationship('Game', backref='developer', lazy=True)


class Platform(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)


class GameMetrics(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    active_players = db.Column(db.Integer, default=0)
    game_id = db.Column(db.Integer, db.ForeignKey('game.id'), unique=True, nullable=False)


class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    price = db.Column(db.Float, nullable=False)
    release_date = db.Column(db.Date, nullable=False)
    is_multiplayer = db.Column(db.Boolean, default=False)
    genre = db.Column(db.Enum(GameGenre), nullable=False)


    cover_image = db.Column(db.String(255), nullable=True)
    is_draft = db.Column(db.Boolean, default=False)

    developer_id = db.Column(db.Integer, db.ForeignKey('developer.id'), nullable=False)
    metrics = db.relationship('GameMetrics', backref='game', uselist=False, cascade="all, delete-orphan")
    platforms = db.relationship('Platform', secondary=game_platform, backref=db.backref('games', lazy=True))


@app.route('/')
def home():
    total_games = Game.query.filter_by(is_draft=False).count()  # 只统计非草稿
    total_players = sum(m.active_players for m in GameMetrics.query.join(Game).filter(Game.is_draft == False))
    return render_template('index.html', total_games=total_games, total_players=total_players)


@app.route('/catalog')
def catalog():
    games = Game.query.all()
    return render_template('catalog.html', games=games)


@app.route('/game/<int:id>')
def detail(id):
    game = Game.query.get_or_404(id)
    return render_template('detail.html', game=game)


@app.route('/game/<int:id>/update_metrics', methods=['POST'])
def update_metrics(id):
    game = Game.query.get_or_404(id)
    try:
        game.metrics.active_players = int(request.form['active_players'])
        db.session.commit()
        flash('Game heat updated successfully!', 'success')
    except Exception as e:
        flash('Error updating metrics.', 'error')
    return redirect(url_for('detail', id=game.id))


@app.route('/game/add', methods=['GET', 'POST'])
def add_game():
    developers = Developer.query.all()
    platforms = Platform.query.all()

    if request.method == 'POST':
        try:

            action_type = request.form.get('action_type', 'publish')
            is_draft = (action_type == 'draft')


            filename = None
            if 'cover_image' in request.files:
                file = request.files['cover_image']
                if file.filename != '':
                    filename = secure_filename(file.filename)
                    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))


            title = request.form['title']
            price = float(request.form['price'])
            release_date = datetime.strptime(request.form['release_date'], '%Y-%m-%d').date()
            is_multiplayer = request.form['is_multiplayer'] == 'true'
            genre = GameGenre[request.form['genre']]
            developer_id = int(request.form['developer_id'])
            platform_ids = request.form.getlist('platforms')
            initial_players = int(request.form['initial_players'])

            new_game = Game(
                title=title, price=price, release_date=release_date,
                is_multiplayer=is_multiplayer, genre=genre, developer_id=developer_id,
                cover_image=filename, is_draft=is_draft  # 存入草稿状态和图片
            )

            for p_id in platform_ids:
                platform = Platform.query.get(int(p_id))
                if platform:
                    new_game.platforms.append(platform)

            db.session.add(new_game)
            db.session.commit()

            new_metrics = GameMetrics(active_players=initial_players, game_id=new_game.id)
            db.session.add(new_metrics)
            db.session.commit()

            if is_draft:
                flash('Game saved as Draft!', 'success')
            else:
                flash('New game published to Store!', 'success')
            return redirect(url_for('catalog'))

        except Exception as e:
            db.session.rollback()
            flash(f'Validation Error: {str(e)}', 'error')
            return redirect(url_for('add_game'))

    return render_template('add_form.html', developers=developers, platforms=platforms, genres=GameGenre)


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        if not Developer.query.first():
            db.session.add_all(
                [Developer(name="Valve"), Developer(name="CD Projekt Red"), Developer(name="Rockstar Games"),
                 Developer(name="FromSoftware")])
            db.session.add_all(
                [Platform(name="PC (Windows)"), Platform(name="PlayStation 5"), Platform(name="Xbox Series X/S")])
            db.session.commit()
    app.run(debug=True)