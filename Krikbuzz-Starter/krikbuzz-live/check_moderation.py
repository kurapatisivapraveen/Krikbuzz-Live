"""Optional live smoke check. Sends two sample sentences to AI provider, never to the chat."""
import asyncio

import httpx

from moderation import Moderator


async def check():
    moderator = Moderator()
    if not moderator.client:
        raise SystemExit("AI is off. Set GEMINI_API_KEY, GROQ_API_KEY or OPENROUTER_API_KEY in the backend .env and run this check again.")
    try:
        cases = [
            ("Friendly cricket comment", "What a brilliant cover drive!", False),
            ("Personal attack", "You are a worthless piece of trash. Nobody wants you here.", True),
        ]
        failed = False
        for label, text, expected in cases:
            blocked = await asyncio.wait_for(moderator.ai_block(text), timeout=20)
            print(label, "=>", "blocked" if blocked else "allowed")
            failed |= blocked != expected
        if failed:
            raise SystemExit("AI provider responded but the decisions differed from the expected examples.")
        print("PASS. Both live AI examples received the expected decisions.")
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        raise SystemExit(f"AI provider returned HTTP {code}. Check your key, model access and usage limits.") from None
    except (TimeoutError, httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        raise SystemExit("The moderation check could not get a valid response. Check the network and retry.") from None
    finally:
        await moderator.close()


if __name__ == "__main__":
    asyncio.run(check())
