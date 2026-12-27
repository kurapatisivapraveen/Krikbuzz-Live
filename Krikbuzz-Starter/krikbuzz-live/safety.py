"""Small offline check used for both display names and chat."""
import re
import unicodedata


def local_block(text):
    clean = unicodedata.normalize("NFKC", text).casefold()
    clean = "".join(c for c in clean if unicodedata.category(c) != "Cf")
    clean = clean.translate(str.maketrans("01345@$", "oieasas"))
    words = re.sub(r"[\W_]+", " ", clean)
    abusive = re.search(
        r"\b(idiots?|stupid|morons?|bastards?|assholes?|losers?|fuck\w*|shit|bitch|"
        r"dumbass|hate you|kill (you|yourself)|go die|shut up|chutiya|madarchod|"
        r"behenchod|bhenchod|bewakoof|kys|worthless (piece of )?(trash|garbage)|"
        r"(you|u) (are |re |r )?(a |an )?(worthless|trash|garbage|disgrace)|"
        r"piece of (trash|garbage)|go (and )?die)\b", words,
    )
    return bool(abusive) or any(term in clean for term in (
        "बेवकूफ", "चूतिया", "मादरचोद", "बेवकूफ़", "చెత్త వెధవ", "వెధవ", "లంజకొడుకు",
    ))


def public_name(name):
    # Existing accounts keep their saved names. Hide abusive names on public surfaces.
    return "Fan" if "@" in name or local_block(name) else name
