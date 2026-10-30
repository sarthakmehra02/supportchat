"""
NLTK Defect & Customer Intent Classifier Service.
Uses NLTK tokenization, POS tagging, and sentiment/intent heuristics
to validate customer defect statements.
"""

import re
import nltk

# Fast non-blocking check for basic NLTK data
try:
    try:
        nltk.data.find('tokenizers/punkt')
    except LookupError:
        nltk.download('punkt', quiet=True)

    from nltk.sentiment.vader import SentimentIntensityAnalyzer
    from nltk.tokenize import word_tokenize
    try:
        vader_analyzer = SentimentIntensityAnalyzer()
    except Exception:
        vader_analyzer = None
    NLTK_AVAILABLE = True
except Exception:
    NLTK_AVAILABLE = False
    vader_analyzer = None

class NLTKIntentClassifier:
    """
    Classifies customer input during COLLECT_DEFECT phase into:
    1. 'INVALID_BUYERS_REMORSE': "don't like it", "changed mind", "ugly" -> Auto-Reject
    2. 'OFF_TOPIC_OR_ABUSIVE': "shut up", "hello", "foo", "screw you" -> Re-prompt user
    3. 'TOO_SHORT_OR_GIBBERISH': "a", "asdf", "broken" (single word without context) -> Re-prompt user
    4. 'VALID_DEFECT_DESCRIPTION': Genuine defect description -> Proceed to photo upload
    """

    OFF_TOPIC_EXPRESSIONS = {
        "shut up", "shutup", "fuck", "screw you", "go away", "hello", "hi", "hey",
        "whatever", "who cares", "bye", "ok", "okay", "yes", "no", "test", "testing",
        "who are you", "what is this", "lol", "lmao", "idk", "nevermind", "nothing"
    }

    BUYERS_REMORSE_KEYWORDS = {
        "dont like", "don't like", "dislike", "changed my mind", "change of mind",
        "not my style", "ugly", "found cheaper", "don't want", "dont want",
        "no longer need", "accidental purchase", "bought by mistake", "just don't like",
        "wrong size", "unhappy with color", "prefers another"
    }

    DEFECT_KEYWORDS = {
        "broken", "damaged", "cracked", "faulty", "defective", "scratched", "dent",
        "dented", "working", "work", "turn on", "turning on", "power", "charge",
        "charging", "battery", "display", "screen", "button", "speaker", "audio",
        "noise", "sound", "leak", "leaking", "torn", "tearing", "dirty", "smell",
        "malfunction", "malfunctioning", "died", "dead", "loose", "stopped", "fail",
        "failed", "shattered", "chipped", "snapped", "melted", "burned", "burning"
    }

    @staticmethod
    def classify_input(text: str) -> dict:
        text_clean = (text or "").lower().strip()
        words = re.findall(r'\b\w+\b', text_clean)

        # 1. NLTK Tokenization if available
        if NLTK_AVAILABLE:
            try:
                tokens = word_tokenize(text_clean)
                words = [t for t in tokens if t.isalnum()]
            except Exception:
                pass

        # Check 1: Off-Topic / Abusive / Non-sequitur (e.g. "Shut up")
        if text_clean in NLTKIntentClassifier.OFF_TOPIC_EXPRESSIONS or any(w in NLTKIntentClassifier.OFF_TOPIC_EXPRESSIONS for w in words):
            return {
                "category": "OFF_TOPIC_OR_ABUSIVE",
                "is_valid_defect": False,
                "reason": "Please provide a valid description of the defect or physical damage to your product.",
                "action": "re_prompt"
            }

        # Check 2: Buyer's Remorse (e.g. "I don't like it")
        if any(remorse in text_clean for remorse in NLTKIntentClassifier.BUYERS_REMORSE_KEYWORDS):
            return {
                "category": "INVALID_BUYERS_REMORSE",
                "is_valid_defect": False,
                "reason": "Personal preference or change of mind ('I don't like it') is not eligible for a product defect refund.",
                "action": "auto_reject"
            }

        # Check 3: Too short or gibberish (e.g. < 2 words unless contains explicit defect keyword)
        has_defect_kw = any(kw in text_clean for kw in NLTKIntentClassifier.DEFECT_KEYWORDS)

        if len(words) < 2 and not has_defect_kw:
            return {
                "category": "TOO_SHORT_OR_GIBBERISH",
                "is_valid_defect": False,
                "reason": "Your defect description is too short. Please explain what is wrong with the product in more detail.",
                "action": "re_prompt"
            }

        # Check 4: NLTK Sentiment Check (Extremely negative non-defect rant check)
        if NLTK_AVAILABLE and vader_analyzer and not has_defect_kw:
            scores = vader_analyzer.polarity_scores(text)
            # Extremely negative sentiment without any defect keyword (e.g. "this is garbage useless trash")
            if scores['compound'] < -0.6 and len(words) < 5:
                return {
                    "category": "OFF_TOPIC_OR_ABUSIVE",
                    "is_valid_defect": False,
                    "reason": "Please describe the specific physical or functional defect with your product (e.g. cracked screen, won't turn on).",
                    "action": "re_prompt"
                }

        # Passed all checks -> Valid Defect Claim!
        return {
            "category": "VALID_DEFECT_DESCRIPTION",
            "is_valid_defect": True,
            "reason": "Valid defect description provided.",
            "action": "proceed"
        }

nltk_classifier = NLTKIntentClassifier()
