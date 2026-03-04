from flask import Flask, render_template, url_for, redirect, session, request
import sqlite3

app = Flask(__name__)
app.secret_key = "supersecretkey"

db = "database.db"

def get_db():
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    return conn


# Routes

@app.route('/')
def index():
    return render_template("index.html")


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        age = request.form.get('age')
        password = request.form.get('password')

        conn = get_db()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO user (username, email, age, password)
                VALUES (?, ?, ?, ?)
            """, (username, email, age, password))
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            return "Username or email already in use", 400

        conn.close()
        return redirect(url_for("login"))

    return render_template("signup.html")


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM user WHERE username=? AND password=?
        """, (username, password))

        user = cursor.fetchone()
        conn.close()

        if user:
            session['user_id'] = user['id']
            nextUrl = session.get('nextUrl', url_for('index'))
            session.pop('nextUrl', None)
            return redirect(nextUrl)
        else:
            return render_template("login.html", error="Invalid username or password")

    return render_template("login.html")


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    return redirect(url_for('index'))


@app.route('/quizzes')
def quizzes():
    if 'user_id' not in session:
        session['nextUrl'] = request.url
        return redirect(url_for("login"))

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM quiz")
    quizzes = cursor.fetchall()

    quiz_list = []
    for quiz in quizzes:
        cursor.execute("SELECT question_id FROM questions WHERE quiz_id=? ORDER BY question_id ASC LIMIT 1", (quiz['quiz_id'],))
        first_question = cursor.fetchone()
        first_question_id = first_question['question_id'] if first_question else None
        quiz_list.append({'quiz': quiz, 'first_question_id': first_question_id})

    cursor.execute("SELECT username FROM user WHERE id=?", (session['user_id'],))
    user = cursor.fetchone()

    conn.close()

    return render_template("quizzes.html", quiz_list=quiz_list, username=user['username'])


# Quiz
from flask import session, redirect, url_for, request, flash

@app.route('/quiz/<int:quiz_id>/start')
def start_quiz(quiz_id):
    if 'user_id' not in session:
        session['nextUrl'] = request.url
        flash("Please log in to start the quiz.")
        return redirect(url_for('login'))


    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT question_id FROM questions WHERE quiz_id=? ORDER BY question_id ASC LIMIT 1",
            (quiz_id,)
        )
        first_question = cursor.fetchone()

    if not first_question:
        flash("This quiz doesn't have any questions yet.")
        return redirect(url_for('index'))

    session[f'quiz_{quiz_id}_score'] = 0
    session.modified = True 

    return redirect(url_for('show_question', 
                            quiz_id=quiz_id, 
                            question_id=first_question['question_id']))


@app.route('/quiz/<int:quiz_id>/question/<int:question_id>')
def show_question(quiz_id, question_id):
    if 'user_id' not in session:
        session['nextUrl'] = request.url
        return redirect(url_for('login'))

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM questions WHERE quiz_id=? AND question_id=?",
        (quiz_id, question_id)
    )
    question = cursor.fetchone()
    conn.close()

    if not question:
        return "Question not found", 404

    return render_template("questionPage.html", question=question, quiz_id=quiz_id)


# Submit question
@app.route('/quiz/<int:quiz_id>/question/<int:question_id>/submit', methods=['POST'])
def submit_question(quiz_id, question_id):
    if 'user_id' not in session:
        session['nextUrl'] = request.url
        return redirect(url_for('login'))

    selected_answer = request.form.get('answer')

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM questions WHERE question_id=?", (question_id,))
    question = cursor.fetchone()

    score_key = f'quiz_{quiz_id}_score'
    answered_key = f'quiz_{quiz_id}_answered'
    answered_questions = session.get(answered_key, [])

    if question_id not in answered_questions:
        score = session.get(score_key, 0)
        if selected_answer == question['correct_answer']:
            score += 1
        session[score_key] = score
        answered_questions.append(question_id)
        session[answered_key] = answered_questions

    cursor.execute("SELECT question_id FROM questions WHERE quiz_id=? ORDER BY question_id ASC", (quiz_id,))
    all_questions = [q['question_id'] for q in cursor.fetchall()]
    conn.close()

    next_question_id = None
    for q_id in all_questions:
        if q_id not in answered_questions:
            next_question_id = q_id
            break

    if next_question_id:
        return redirect(url_for('show_question', quiz_id=quiz_id, question_id=next_question_id))
    else:
        total_questions = len(all_questions)
        final_score = session.pop(score_key, 0)
        session.pop(answered_key, None)
        return render_template("quiz_complete.html", score=final_score, total=total_questions)

# dbTables

def create_tables():
    conn = get_db()
    cursor = conn.cursor()

    # Users
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT UNIQUE,
            password TEXT NOT NULL,
            age INTEGER NOT NULL
        )
    """)

    # Quizzes
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS quiz (
            quiz_id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL,
            picture TEXT
        )
    """)

    # Questions
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS questions (
            question_id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_id INTEGER NOT NULL,
            question TEXT NOT NULL,
            answer_options TEXT NOT NULL,
            correct_answer TEXT NOT NULL,
            UNIQUE(quiz_id, question),
            FOREIGN KEY (quiz_id) REFERENCES quiz(quiz_id)
        )
    """)

    conn.commit()
    conn.close()


def seed_quizzes():
    conn = get_db()
    cursor = conn.cursor()

    quizzes = [
        ("English", "English language quiz", ""),
        ("Maths", "Simple maths quiz", ""),
        ("French", "Basic French quiz", ""),
        ("Garv", "Little quiz about Garv", "")
    ]


    cursor.executemany("""
        INSERT OR IGNORE INTO quiz (subject, description, picture)
        VALUES (?, ?, ?)
    """, quizzes)

    conn.commit()
    conn.close()


def seed_questions():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM questions")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    questions = [
        (1, "What is the capital of France?", "Paris|London|Rome|Berlin", "Paris"),
        (1, "What is the capital of England?", "London|Paris|Rome|Madrid", "London"),
        (2, "What is 5 + 5?", "8|9|10|11", "10"),
        (2, "What is 12 - 7?", "3|4|5|6", "5"),
        (3, "What does 'Bonjour' mean?", "Hello|Goodbye|Please|Thanks", "Hello"),
        (4, "How many meals does Garv have a day?", "2|3|67|None", "67"),
        (4, "Is Garv predator or prey?", "Predator|Prey|Both", "Both"),
        (4, "Where will Garv be getting a tattoo?", "Neck|Face|Back of his chest|Lower back|All of the above", "All of the above"),
    ]


    cursor.executemany("""
        INSERT OR IGNORE INTO questions (quiz_id, question, answer_options, correct_answer)
        VALUES (?, ?, ?, ?)
    """, questions)

    conn.commit()
    conn.close()



if __name__ == "__main__":
    create_tables()
    seed_quizzes()
    seed_questions()
    app.run(debug=True)