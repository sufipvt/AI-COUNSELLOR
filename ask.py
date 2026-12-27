# quick way to try the bot from the terminal:  python ask.py
from app.graph import counsellor

for event in counsellor.stream({
    "question": "What is the tuition fee at XYZ Medical College?"
}):
    print(event)