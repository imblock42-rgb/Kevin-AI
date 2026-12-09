import re
import unicodedata
from difflib import SequenceMatcher


_TOKEN_ALIASES = {
    "youtube": "youtube",
    "youtub": "youtube",
    "yotube": "youtube",
    "yutube": "youtube",
    "ютуб": "youtube",
    "ютуба": "youtube",
    "ютубе": "youtube",
    "ютубу": "youtube",
    "ютюб": "youtube",
    "ютюбе": "youtube",
    "ютут": "youtube",
    "ютубчик": "youtube",
    "discord": "discord",
    "дискорд": "discord",
    "дискорде": "discord",
    "telegram": "telegram",
    "телеграм": "telegram",
    "телеграмм": "telegram",
    "телеграме": "telegram",
    "зум": "zoom",
    "зуме": "zoom",
    "zoom": "zoom",
    "microsoftteams": "teams",
    "teams": "teams",
    "тимс": "teams",
    "spotify": "spotify",
    "спотифай": "spotify",
    "steam": "steam",
    "стим": "steam",
}
_COMMAND_VERBS = {
    "открой",
    "откройте",
    "открыть",
    "открывай",
    "запусти",
    "запустите",
    "запустить",
    "запускай",
    "включи",
    "включите",
    "включить",
    "покажи",
    "покажите",
    "зайди",
    "зайдите",
    "зайти",
    "перейди",
    "перейдите",
    "перейти",
}
_SEARCH_VERBS = {
    "найди",
    "найдите",
    "найти",
    "поищи",
    "поищите",
    "ищи",
    "ищите",
    "загугли",
    "загуглите",
}
_FILLER_WORDS = {
    "а",
    "в",
    "давай",
    "мне",
    "ну",
    "на",
    "пожалуйста",
    "сейчас",
    "эй",
}
_MIN_SCORE = 0.82
_MIN_SCORE_MARGIN = 0.08


def normalize_command(text):
    normalized = unicodedata.normalize("NFKC", text).casefold().replace("ё", "е")
    tokens = re.findall(r"[a-zа-я0-9]+", normalized)
    result = []
    for token in tokens:
        if token in _FILLER_WORDS or token in {"www", "com", "ru"}:
            continue
        token = _TOKEN_ALIASES.get(token, token)
        if token in _SEARCH_VERBS:
            token = "найди"
        elif token in _COMMAND_VERBS:
            token = "открой"
        result.append(token)
    return " ".join(result)


def _intent(text):
    tokens = set(re.findall(r"[a-zа-яё0-9]+", text.casefold().replace("ё", "е")))
    if tokens.intersection({"приложение", "приложения", "application", "app"}):
        return "launch"
    if tokens.intersection(_SEARCH_VERBS):
        return "search"
    if tokens.intersection(_COMMAND_VERBS):
        if tokens.intersection(
            {
                "запусти",
                "запустите",
                "запустить",
                "запускай",
                "включи",
                "включите",
                "включить",
            }
        ):
            return "launch"
        return "open"
    return None


def _intent_buckets(query_intent, commands):
    if query_intent is None:
        return [commands]
    preferred = [
        command for command in commands if _intent(command[0]) == query_intent
    ]
    fallback_action = {
        "open": "launch_app",
        "launch": "open_url",
    }.get(query_intent)
    if fallback_action:
        fallback = [
            command
            for command in commands
            if (command[1].get("action") or {}).get("type") == fallback_action
        ]
        if fallback:
            return [bucket for bucket in (preferred, fallback) if bucket]
    return [preferred] if preferred else []


def _token_similarity(left, right):
    return SequenceMatcher(None, left, right, autojunk=False).ratio()


def _token_f1(left_tokens, right_tokens):
    if not left_tokens or not right_tokens:
        return 0.0
    precision = sum(
        max(_token_similarity(token, candidate) for candidate in right_tokens)
        for token in left_tokens
    ) / len(left_tokens)
    recall = sum(
        max(_token_similarity(token, candidate) for candidate in left_tokens)
        for token in right_tokens
    ) / len(right_tokens)
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def _score(query, candidate):
    sequence_score = SequenceMatcher(None, query, candidate, autojunk=False).ratio()
    token_score = _token_f1(query.split(), candidate.split())
    return max(sequence_score, token_score)


def _same_effect(left, right):
    return (
        left.get("action") == right.get("action")
        and left.get("reply") == right.get("reply")
        and left.get("emotion", "neutral") == right.get("emotion", "neutral")
    )


def match_command(text, commands):
    query = normalize_command(text)
    if not query:
        return None

    query_intent = _intent(text)
    normalized_commands = [
        (trigger, entry, normalize_command(trigger))
        for trigger, entry in commands.items()
    ]
    commands_by_intent = [
        (trigger, entry)
        for trigger, entry, _normalized in normalized_commands
    ]
    for bucket in _intent_buckets(query_intent, commands_by_intent):
        eligible = {trigger for trigger, _entry in bucket}
        exact_matches = [
            (trigger, entry)
            for trigger, entry, normalized_trigger in normalized_commands
            if normalized_trigger == query and trigger in eligible
        ]
        if exact_matches:
            if all(
                _same_effect(exact_matches[0][1], match[1])
                for match in exact_matches[1:]
            ):
                return exact_matches[0]
            return None

        ranked = sorted(
            (
                (_score(query, normalized_trigger), trigger, entry)
                for trigger, entry, normalized_trigger in normalized_commands
                if normalized_trigger and trigger in eligible
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        if not ranked or ranked[0][0] < _MIN_SCORE:
            continue
        if (
            len(ranked) > 1
            and ranked[0][0] - ranked[1][0] < _MIN_SCORE_MARGIN
            and not _same_effect(ranked[0][2], ranked[1][2])
        ):
            return None
        return ranked[0][1], ranked[0][2]
    return None
