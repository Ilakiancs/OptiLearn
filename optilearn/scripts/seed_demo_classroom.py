"""Fill the local classroom with demo students, mastery, courses, quizzes, and classes.

Safe to run again. It replaces rows it created (ids starting with demo-) and refreshes
Susil's demo mastery and quiz rows. It does not remove other students or files.

Every student PIN this script writes, including Susil's, is 1234.
Regular teachers it creates sign in with password 123456. Tharushi stays the admin.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "optilearn.db"
MATERIALS_DIR = ROOT / "data" / "materials" / "demo"
PIN = "1234"
TEACHER_PASSWORD = "123456"
SUSIL_ID = "e119a445-8cde-4de7-8ee1-56d18061a932"
SUSIL_NAME = "Susil Weerasinghe"
ADMIN_NAME = "Tharushi Dissanayake"

TEACHERS = [
    ("demo-teacher-malini", "Malini Jayawardena", "malini"),
    ("demo-teacher-ruwan", "Ruwan Bandara", "ruwan"),
    ("demo-teacher-deepa", "Deepa Selvan", "deepa"),
]

TOPICS = ("Science", "Mathematics", "English", "History")

STUDENTS = [
    # id, name, username, language, grade, age, days_since_active
    ("demo-nimal", "Nimal Jayasuriya", "nimal", "si", "6th", 11, 0),
    ("demo-amina", "Amina Rahim", "amina", "ta", "7th", 12, 0),
    ("demo-kavindi", "Kavindi Silva", "kavindi", "si", "9th", 14, 6),
    ("demo-rishan", "Rishan Fernando", "rishan", "ta", "5th", 10, 1),
    ("demo-fathima", "Fathima Nazeer", "fathima", "ta", "8th", 13, 0),
    ("demo-sanduni", "Sanduni Wickramasinghe", "sanduni", "si", "10th", 15, 0),
    ("demo-dineth", "Dineth Perera", "dineth", "en", "7th", 12, 2),
]

# Mastery from 0 to 1. Missing topics stay grey on the heatmap.
MASTERY = {
    SUSIL_ID: {"Science": 0.86, "Mathematics": 0.64, "English": 0.47, "History": 0.78},
    "demo-nimal": {"Science": 0.41, "Mathematics": 0.28, "English": 0.36, "History": 0.52},
    "demo-amina": {"Science": 0.58, "Mathematics": 0.81, "English": 0.44, "History": 0.63},
    "demo-kavindi": {"Science": 0.72, "Mathematics": 0.69, "English": 0.77, "History": 0.84},
    "demo-rishan": {"Science": 0.22, "Mathematics": 0.31, "English": 0.18},
    "demo-fathima": {"Science": 0.66, "Mathematics": 0.54, "English": 0.71, "History": 0.49},
    "demo-sanduni": {"Science": 0.91, "Mathematics": 0.88, "English": 0.93, "History": 0.86},
    "demo-dineth": {"Science": 0.55, "Mathematics": 0.38, "English": 0.82, "History": 0.46},
}

MATERIALS = [
    (
        "demo-mat-science",
        "How plants make food",
        "Science",
        "how-plants-make-food.txt",
        """How plants make food

Plants make their own food. They take in water through their roots and carbon dioxide through small openings in their leaves. With sunlight, the green pigment chlorophyll turns these into glucose and oxygen. This process is called photosynthesis.

The glucose gives the plant energy to grow. The oxygen goes back into the air. Without photosynthesis, people and animals would not have the oxygen they breathe or the food chains that start with plants.

In class, look at a leaf and name the three things a plant needs: sunlight, water, and carbon dioxide.
""",
    ),
    (
        "demo-mat-maths",
        "Fractions in everyday life",
        "Mathematics",
        "fractions-in-everyday-life.txt",
        """Fractions in everyday life

A fraction names part of a whole. One half is 1/2. One quarter is 1/4. Two quarters is the same amount as one half, so 2/4 = 1/2.

If a class of 40 students is split into four equal groups, each group has 10 students. That group is 1/4 of the class. If three groups go to the science lab, 3/4 of the class is in the lab.

When you add fractions, the parts must be the same size. 1/4 + 1/4 = 2/4, which simplifies to 1/2.
""",
    ),
    (
        "demo-mat-english",
        "The water cycle",
        "English",
        "the-water-cycle.txt",
        """The water cycle

Water moves in a cycle. The sun heats water in rivers and the sea, and the water becomes vapour. This is evaporation. The vapour rises, cools, and forms clouds. This is condensation.

When the drops in a cloud become heavy, they fall as rain. This is precipitation. The rain runs into rivers and the sea, and the cycle begins again.

Try telling this story in your own words: sun, vapour, cloud, rain, river.
""",
    ),
    (
        "demo-mat-history",
        "Sri Lanka's independence",
        "History",
        "sri-lanka-independence.txt",
        """Sri Lanka's independence

On 4 February 1948, Ceylon became an independent country after more than a century of British rule. The day is now marked as Independence Day.

People remember the leaders who campaigned for self-rule, and the change of the country's name to Sri Lanka in 1972. Independence Day is a public holiday, with a national ceremony and school events across the island.

A useful question for class: what changed for ordinary people when the country governed itself?
""",
    ),
]

QUIZZES = [
    (
        "demo-quiz-science",
        "Science check: photosynthesis",
        "Science",
        [
            {
                "question": "What do plants use to make their food?",
                "options": ["Sunlight, water, and carbon dioxide", "Only soil", "Only oxygen", "Salt water"],
                "correct_answer": "Sunlight, water, and carbon dioxide",
                "explanation": "Photosynthesis needs sunlight, water, and carbon dioxide.",
            },
            {
                "question": "What gas do plants release during photosynthesis?",
                "options": ["Oxygen", "Nitrogen", "Helium", "Carbon monoxide"],
                "correct_answer": "Oxygen",
                "explanation": "Plants release oxygen, which people and animals breathe.",
            },
            {
                "question": "Where does a plant take in most of its water?",
                "options": ["Through the roots", "Through the flowers", "Through the bark only", "From the clouds directly"],
                "correct_answer": "Through the roots",
                "explanation": "Roots draw water up from the soil.",
            },
        ],
    ),
    (
        "demo-quiz-maths",
        "Mathematics check: fractions",
        "Mathematics",
        [
            {
                "question": "Which fraction is equal to 1/2?",
                "options": ["2/4", "1/4", "1/3", "3/4"],
                "correct_answer": "2/4",
                "explanation": "2/4 simplifies to 1/2.",
            },
            {
                "question": "A class of 40 is split into 4 equal groups. How many students are in one group?",
                "options": ["10", "4", "20", "8"],
                "correct_answer": "10",
                "explanation": "40 divided by 4 is 10, which is one quarter of the class.",
            },
            {
                "question": "What is 1/4 + 1/4?",
                "options": ["1/2", "1/8", "2/8", "1/4"],
                "correct_answer": "1/2",
                "explanation": "1/4 + 1/4 = 2/4 = 1/2.",
            },
        ],
    ),
    (
        "demo-quiz-english",
        "English check: the water cycle",
        "English",
        [
            {
                "question": "What is evaporation?",
                "options": ["Water turning into vapour", "Rain falling", "Clouds forming", "Rivers flowing to the sea"],
                "correct_answer": "Water turning into vapour",
                "explanation": "Heat turns liquid water into vapour.",
            },
            {
                "question": "What is condensation?",
                "options": ["Vapour cooling into clouds", "Rain hitting the ground", "Water soaking into soil", "Ice melting"],
                "correct_answer": "Vapour cooling into clouds",
                "explanation": "Cooling vapour forms droplets and clouds.",
            },
            {
                "question": "What is precipitation?",
                "options": ["Rain or snow falling", "The sun heating the sea", "A river changing course", "A plant making food"],
                "correct_answer": "Rain or snow falling",
                "explanation": "Precipitation is water falling from clouds.",
            },
        ],
    ),
    (
        "demo-quiz-history",
        "History check: independence",
        "History",
        [
            {
                "question": "When did Ceylon become independent?",
                "options": ["4 February 1948", "4 February 1972", "15 August 1947", "1 January 1950"],
                "correct_answer": "4 February 1948",
                "explanation": "Independence was on 4 February 1948.",
            },
            {
                "question": "What is 4 February called in Sri Lanka today?",
                "options": ["Independence Day", "Republic Day only", "New Year", "Vesak"],
                "correct_answer": "Independence Day",
                "explanation": "4 February is Independence Day.",
            },
            {
                "question": "In which year did the country take the name Sri Lanka?",
                "options": ["1972", "1948", "1956", "1983"],
                "correct_answer": "1972",
                "explanation": "The name Sri Lanka was adopted in 1972.",
            },
        ],
    ),
]


def level_for(score: float) -> str:
    if score >= 0.75:
        return "advanced"
    if score >= 0.40:
        return "intermediate"
    return "beginner"


def secret_hash(secret: str) -> str:
    return bcrypt.hashpw(secret.encode(), bcrypt.gensalt()).decode()


def clear_previous(db: sqlite3.Connection) -> None:
    demo_students = [row[0] for row in STUDENTS]
    topic_marks = ",".join("?" for _ in TOPICS)
    db.execute("DELETE FROM messages WHERE id LIKE 'demo-%' OR session_id LIKE 'demo-%'")
    db.execute("DELETE FROM class_notes WHERE id LIKE 'demo-%'")
    db.execute("DELETE FROM quiz_results WHERE id LIKE 'demo-%'")
    db.execute("DELETE FROM sessions WHERE id LIKE 'demo-%'")
    db.execute(
        f"""
        DELETE FROM topic_mastery
        WHERE student_id LIKE 'demo-%'
           OR (student_id = ? AND topic IN ({topic_marks}))
        """,
        (SUSIL_ID, *TOPICS),
    )
    db.execute("DELETE FROM live_class_translations WHERE id LIKE 'demo-%'")
    db.execute("DELETE FROM live_class_notes WHERE id LIKE 'demo-%'")
    db.execute("DELETE FROM live_class_chunks WHERE id LIKE 'demo-%'")
    db.execute("DELETE FROM live_class_participants WHERE id LIKE 'demo-%'")
    db.execute("DELETE FROM live_classes WHERE id LIKE 'demo-%'")
    db.execute("DELETE FROM materials WHERE id LIKE 'demo-%'")
    db.execute("DELETE FROM teacher_quizzes WHERE id LIKE 'demo-%'")
    db.execute("DELETE FROM scheduled_classes WHERE id LIKE 'demo-%'")
    db.execute(
        f"DELETE FROM students WHERE id IN ({','.join('?' for _ in demo_students)})",
        demo_students,
    )
    db.execute(
        """
        DELETE FROM teacher_sessions
        WHERE teacher_id IN (SELECT id FROM teachers WHERE id LIKE 'demo-teacher-%')
        """
    )
    db.execute("DELETE FROM teachers WHERE id LIKE 'demo-teacher-%'")


def main() -> None:
    if not DB_PATH.exists():
        sys.exit(f"No database at {DB_PATH}. Start OptiLearn once, then run this again.")

    MATERIALS_DIR.mkdir(parents=True, exist_ok=True)
    for _mid, _title, _subject, filename, body in MATERIALS:
        (MATERIALS_DIR / filename).write_text(body.strip() + "\n", encoding="utf-8")

    local_now = datetime.now().replace(microsecond=0)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    monday = (local_now - timedelta(days=local_now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    hashed = secret_hash(PIN)
    teacher_hashed = secret_hash(TEACHER_PASSWORD)

    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        teacher = db.execute(
            "SELECT id, username, display_name FROM teachers WHERE is_active = 1 ORDER BY created_at LIMIT 1"
        ).fetchone()
        if teacher is None:
            sys.exit("Create the teacher account first, then run this again.")
        teacher_id = teacher["id"]
        admin_username = teacher["username"]
        admin_name = teacher["display_name"] or teacher["username"]
        susil = db.execute("SELECT id FROM students WHERE id = ?", (SUSIL_ID,)).fetchone()
        if susil is None:
            sys.exit("Susil's student record is not in this database.")

        clear_previous(db)

        db.execute(
            """
            UPDATE teachers
            SET display_name = ?, password_hash = ?, initial_password = ?, original_password_hash = ?
            WHERE id = ?
            """,
            (ADMIN_NAME, teacher_hashed, TEACHER_PASSWORD, teacher_hashed, teacher_id),
        )
        admin_name = ADMIN_NAME

        for tid, name, username in TEACHERS:
            db.execute(
                """
                INSERT INTO teachers (
                    id, username, password_hash, display_name, is_admin,
                    original_password_hash, initial_password, created_by, created_at, is_active
                ) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, 1)
                """,
                (
                    tid,
                    username,
                    teacher_hashed,
                    name,
                    teacher_hashed,
                    TEACHER_PASSWORD,
                    teacher_id,
                    now.isoformat(),
                ),
            )

        db.execute(
            "UPDATE students SET name = ?, password_hash = ?, pin_visible = ?, is_registered = 1, last_active = ? WHERE id = ?",
            (SUSIL_NAME, hashed, PIN, now.isoformat(), SUSIL_ID),
        )

        for sid, name, username, language, grade, age, idle_days in STUDENTS:
            seen = (now - timedelta(days=idle_days)).isoformat()
            db.execute(
                """
                INSERT INTO students (
                    id, name, age, language, grade_level, username,
                    password_hash, pin_visible, is_registered, created_at, last_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (sid, name, age, language, grade, username, hashed, PIN, (now - timedelta(days=14)).isoformat(), seen),
            )

        for sid, scores in MASTERY.items():
            for topic, score in scores.items():
                db.execute(
                    """
                    INSERT INTO topic_mastery (student_id, topic, mastery, level, last_updated)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (sid, topic, score, level_for(score), now.isoformat()),
                )

        for mid, title, subject, filename, body in MATERIALS:
            path = MATERIALS_DIR / filename
            db.execute(
                """
                INSERT INTO materials (
                    id, title, subject, file_path, uploaded_by, student_id,
                    source_language, material_type, page_count, preview, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, NULL, 'en', 'text', 1, ?, ?, ?)
                """,
                (mid, title, subject, str(path), teacher_id, body.strip().split("\n\n", 1)[-1][:280], now.isoformat(), now.isoformat()),
            )

        for qid, title, subject, questions in QUIZZES:
            db.execute(
                """
                INSERT INTO teacher_quizzes (id, title, subject, questions, assigned_to, created_by, created_at)
                VALUES (?, ?, ?, ?, 'all', ?, ?)
                """,
                (qid, title, subject, json.dumps(questions), teacher_id, now.isoformat()),
            )

        # A few saved answers so grades and the "stuck on fractions" alert have history.
        quiz_by_subject = {subject: qid for qid, _title, subject, _questions in QUIZZES}
        result_no = 0
        for sid, scores in MASTERY.items():
            for topic, score in scores.items():
                attempts = [score]
                if sid == "demo-nimal" and topic == "Mathematics":
                    attempts = [0.25, 0.30, 0.22, 0.28]
                for offset, attempt in enumerate(attempts):
                    result_no += 1
                    db.execute(
                        """
                        INSERT INTO quiz_results (
                            id, student_id, quiz_id, topic, question_text, student_answer,
                            correct, score, timestamp
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"demo-result-{result_no}",
                            sid,
                            quiz_by_subject[topic],
                            topic,
                            f"{topic} practice",
                            "recorded for the demo",
                            1 if attempt >= 0.5 else 0,
                            attempt,
                            (now - timedelta(days=offset + 1)).isoformat(),
                        ),
                    )

        classes = [
            ("demo-class-science", "Science: How plants make food", "Science", 0, 8, 0, 8, 45),
            ("demo-class-maths", "Mathematics: Fractions", "Mathematics", 1, 9, 0, 9, 45),
            ("demo-class-english", "English: The water cycle", "English", 2, 10, 0, 10, 45),
            ("demo-class-history", "History: Independence Day", "History", 3, 13, 0, 13, 45),
            ("demo-class-live", "Live class: follow along in your language", "English", 4, 8, 30, 9, 15),
        ]
        for cid, title, subject, day, sh, sm, eh, em in classes:
            start = monday + timedelta(days=day, hours=sh, minutes=sm)
            end = monday + timedelta(days=day, hours=eh, minutes=em)
            db.execute(
                """
                INSERT INTO scheduled_classes (
                    id, title, subject, description, start_datetime, end_datetime, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    title,
                    subject,
                    "Demo class for the classroom walkthrough.",
                    start.strftime("%Y-%m-%dT%H:%M"),
                    end.strftime("%Y-%m-%dT%H:%M"),
                    teacher_id,
                    now.isoformat(),
                ),
            )

        db.execute(
            """
            INSERT INTO sessions (id, student_id, started_at, ended_at, message_count, topics_covered)
            VALUES (?, ?, ?, ?, 2, ?)
            """,
            (
                "demo-session-susil",
                SUSIL_ID,
                (now - timedelta(hours=3)).isoformat(),
                (now - timedelta(hours=2, minutes=40)).isoformat(),
                json.dumps(["Science"]),
            ),
        )
        db.executemany(
            "INSERT INTO messages (id, session_id, role, content, timestamp) VALUES (?, ?, ?, ?, ?)",
            [
                (
                    "demo-msg-1",
                    "demo-session-susil",
                    "user",
                    "Can you explain photosynthesis in simple Sinhala?",
                    (now - timedelta(hours=3)).isoformat(),
                ),
                (
                    "demo-msg-2",
                    "demo-session-susil",
                    "assistant",
                    "Plants use sunlight, water, and carbon dioxide to make food. That food is glucose, and they release oxygen. In Sinhala: ශාක හිරු එළිය, ජලය සහ කාබන් ඩයොක්සයිඩ් යොදා ආහාර සාදයි.",
                    (now - timedelta(hours=2, minutes=55)).isoformat(),
                ),
            ],
        )

        db.execute(
            """
            INSERT INTO class_notes (
                id, student_id, session_id, raw_transcript, translated_chunks,
                notes_text, notes_language, subject, faiss_indexed, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'si', 'Science', 0, ?)
            """,
            (
                "demo-note-susil",
                SUSIL_ID,
                "demo-session-susil",
                "Today we learned that plants make food from sunlight, water, and carbon dioxide. They release oxygen.",
                json.dumps(["අද අපි ඉගෙන ගත්තේ ශාක ආහාර සාදන ආකාරයයි."]),
                "Photosynthesis: plants use sunlight, water, and carbon dioxide to make glucose, and they release oxygen.",
                (now - timedelta(hours=2)).isoformat(),
            ),
        )

        started = (now - timedelta(days=1, hours=2)).isoformat()
        ended = (now - timedelta(days=1, hours=1)).isoformat()
        db.execute(
            """
            INSERT INTO live_classes (
                id, teacher_id, title, subject, source_language, audience_type, audience_ids,
                join_code, status, created_at, started_at, ended_at
            ) VALUES (?, ?, ?, 'Science', 'en', 'all', '[]', 'DEMO48', 'ended', ?, ?, ?)
            """,
            (
                "demo-live-science",
                teacher_id,
                "Live class: how plants make food",
                started,
                started,
                ended,
            ),
        )
        db.execute(
            """
            INSERT INTO live_class_chunks (id, session_id, chunk_index, source_text, detected_language, created_at)
            VALUES ('demo-chunk-1', 'demo-live-science', 0, ?, 'en', ?)
            """,
            (
                "Plants make their own food. They use sunlight, water, and carbon dioxide, and they release oxygen.",
                started,
            ),
        )
        db.executemany(
            """
            INSERT INTO live_class_translations (
                id, session_id, chunk_index, target_language, translated_text, status, created_at
            ) VALUES (?, 'demo-live-science', 0, ?, ?, 'ready', ?)
            """,
            [
                (
                    "demo-tr-si",
                    "si",
                    "ශාක තම ආහාර තමන්ම සාදයි. ඒවා හිරු එළිය, ජලය සහ කාබන් ඩයොක්සයිඩ් යොදා ඔක්සිජන් මුදාහරියි.",
                    started,
                ),
                (
                    "demo-tr-ta",
                    "ta",
                    "தாவரங்கள் தமது உணவைத் தாமே தயாரிக்கின்றன. அவை சூரிய ஒளி, நீர், கார்பன் டை ஆக்சைடு ஆகியவற்றைப் பயன்படுத்தி ஆக்சிஜனை வெளியிடுகின்றன.",
                    started,
                ),
            ],
        )
        db.executemany(
            """
            INSERT INTO live_class_notes (id, session_id, target_language, notes_text, status, created_at)
            VALUES (?, 'demo-live-science', ?, ?, 'ready', ?)
            """,
            [
                (
                    "demo-lnote-si",
                    "si",
                    "පන්ති සටහන: ප්‍රභාසංස්ලේෂණයට හිරු එළිය, ජලය සහ කාබන් ඩයොක්සයිඩ් අවශ්‍යයි. ශාක ඔක්සිජන් මුදාහරියි.",
                    ended,
                ),
                (
                    "demo-lnote-ta",
                    "ta",
                    "வகுப்புக் குறிப்பு: ஒளிச்சேர்க்கைக்கு சூரிய ஒளி, நீர், கார்பன் டை ஆக்சைடு தேவை. தாவரங்கள் ஆக்சிஜனை வெளியிடுகின்றன.",
                    ended,
                ),
                (
                    "demo-lnote-en",
                    "en",
                    "Class note: photosynthesis needs sunlight, water, and carbon dioxide. Plants release oxygen.",
                    ended,
                ),
            ],
        )
        db.executemany(
            """
            INSERT INTO live_class_participants (
                id, session_id, student_id, target_language, joined_at, last_seen_at, left_at
            ) VALUES (?, 'demo-live-science', ?, ?, ?, ?, ?)
            """,
            [
                ("demo-lcp-susil", SUSIL_ID, "si", started, ended, ended),
                ("demo-lcp-amina", "demo-amina", "ta", started, ended, ended),
                ("demo-lcp-nimal", "demo-nimal", "si", started, ended, ended),
            ],
        )

        db.commit()
    finally:
        db.close()

    check = sqlite3.connect(DB_PATH)
    counts = {
        name: check.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        for name in (
            "students",
            "topic_mastery",
            "materials",
            "teacher_quizzes",
            "quiz_results",
            "scheduled_classes",
            "live_classes",
        )
    }
    subjects = [
        row[0]
        for row in check.execute(
            """
            SELECT DISTINCT subject FROM (
                SELECT subject FROM materials
                  WHERE subject IS NOT NULL AND subject != '' AND student_id IS NULL
                UNION
                SELECT subject FROM teacher_quizzes
                  WHERE subject IS NOT NULL AND subject != ''
            ) ORDER BY subject
            """
        )
    ]
    check.close()

    print("Demo classroom is ready.")
    print(f"{admin_name} — username: {admin_username} — password: {TEACHER_PASSWORD} — admin")
    for _tid, name, username in TEACHERS:
        print(f"{name} — username: {username} — password: {TEACHER_PASSWORD} — teacher")
    print(f"{SUSIL_NAME} — username: student — PIN: {PIN}")
    for _sid, name, username, language, grade, _age, _idle in STUDENTS:
        print(f"{name} — username: {username} — PIN: {PIN} — {language} — grade {grade}")
    print("Courses:", ", ".join(subjects))
    print("Rows:", ", ".join(f"{name} {count}" for name, count in counts.items()))


if __name__ == "__main__":
    main()
