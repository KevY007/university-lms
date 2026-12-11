"""Fictional, diverse names for demo accounts. No real people; nobody connected to this project."""
from __future__ import annotations

import random
import re
from typing import List, Set, Tuple

FIRST = [
    "Aisha", "Zainab", "Hira", "Sana", "Noor", "Fatima", "Maryam", "Hamza", "Bilal", "Imran", "Daniyal", "Faizan", "Taha", "Saad",
    "Ayaan", "Rayyan", "Samir", "Layla", "Yasmin", "Omar", "Karim", "Rania", "Tariq", "Nadia", "Priya", "Arjun", "Kavya", "Rohan",
    "Ananya", "Vikram", "Meera", "Neha", "Daniel", "Sophie", "Lucas", "Emma", "Oliver", "Grace", "Noah", "Chloe", "Mateo", "Sofia",
    "Lena", "Ravi", "Anika", "Wei", "Mei", "Hiro", "Yuki", "Kwame", "Amara", "Chidi", "Zola", "Tomas", "Elena", "Ivan", "Olga",
    "Farah", "Salma", "Idris", "Zayd", "Ibrahim", "Khadija", "Hana", "Leila", "Jonas", "Astrid", "Mira", "Dev", "Isha", "Kabir",
    "Rhea", "Aarav", "Tara", "Nikhil", "Ayesha", "Sami", "Dalia", "Rami", "Selin", "Emre", "Zeynep", "Lucia", "Mateus", "Inês",
    "Pedro", "Camila", "Joon", "Minseo", "Hana", "Aiko", "Kenji", "Thandi", "Sipho", "Naledi", "Femi", "Ngozi", "Tunde", "Esi",
    "Maya", "Ethan", "Isla", "Owen", "Ruby", "Felix", "Nora", "Hugo", "Clara", "Theo", "Eva", "Leo", "Ada", "Jude", "Iris",
]
LAST = [
    "Qureshi", "Siddiqui", "Ahmed", "Baig", "Chaudhry", "Farooqui", "Haider", "Iqbal", "Javed", "Kazmi", "Lodhi", "Mirza", "Nawaz",
    "Qadri", "Rizvi", "Sheikh", "Tahir", "Usmani", "Wasim", "Zaman", "Patel", "Nair", "Menon", "Gupta", "Reddy", "Iyer", "Kapoor",
    "Okafor", "Mensah", "Adeyemi", "Haddad", "Nasser", "Aziz", "Yilmaz", "Demir", "Kaya", "Novak", "Petrov", "Lindqvist", "Jensen",
    "Fischer", "Moreau", "Ferreira", "Santos", "Tanaka", "Nakamura", "Lim", "Chen", "Wong", "Whitaker", "Hughes", "Bennett", "Foster",
    "Okonkwo", "Dlamini", "Abara", "Costa", "Romero", "Vasquez", "Lopez", "Silva", "Hassan", "Khalil", "Mansour", "Saleh", "Dar",
    "Bhatti", "Memon", "Soomro", "Abbasi", "Malik", "Rahim", "Hashmi", "Gill", "Sandhu", "Bose", "Das", "Sen", "Roy", "Ito", "Kim",
    "Park", "Suzuki", "Hartmann", "Brandt", "Ivanova", "Kowalski", "Nowak", "Papadakis", "Rossi", "Bianchi", "Murphy", "Gallagher",
]

# SHA-256 of lower-case words that must never appear in a generated name or e-mail address (the names of
# people connected to this project, and a few very common honorific-style words). Stored as hashes so
# the list itself does not publish them.
_RESERVED_WORD_HASHES = frozenset({
    "847b7ac7d31c207ed3622dbfe4b8814fa8bfec1c44400a657b6914a5d3e80bdf",
    "48e28eba09bc389f068626a16eaa6381bb867671e3c401125daf3fba6cf3341f",
    "ad29acec7fd0901af3f4a709abec9fbf7d037b2face2833bc3aa3704fdd18424",
    "b70b05ab762fd74f2985326391074f2222c19820ab29055765fd569cab7a9854",
    "c541221ec5f5a9f47288e00e0a502a56987f5b8d0b1542cb668b5bfe583df50f",
    "24cba1263475f27eeaff3b93904b004006720194f2f3c60e7613f109127a4ebb",
    "9818fd6f8448510d5d718d805c0544d34d8da692db1aa180d50b200396ba24ad",
})
# kept for tests that want the number of reserved words
FORBIDDEN = tuple(sorted(_RESERVED_WORD_HASHES))


def _clean(value: str) -> str:
    import unicodedata

    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", value.lower())


def check_not_forbidden(*parts: str) -> None:
    """Raise if any word in ``parts`` (split on non-letters) is reserved."""
    import hashlib

    for part in parts:
        for word in re.split(r"[^a-z]+", (part or "").lower()):
            if word and hashlib.sha256(word.encode()).hexdigest() in _RESERVED_WORD_HASHES:
                raise ValueError("Generated a name containing a reserved word")


def generate_people(rng: random.Random, count: int, domain: str, taken: Set[str]) -> List[Tuple[str, str, str]]:
    """``count`` unique ``(first, last, email)`` triples at ``@domain``."""
    people: List[Tuple[str, str, str]] = []
    guard = 0
    while len(people) < count:
        guard += 1
        if guard > count * 200:
            raise RuntimeError("Could not generate enough unique names")
        first, last = rng.choice(FIRST), rng.choice(LAST)
        try:
            check_not_forbidden(first, last)
        except ValueError:
            continue
        email = f"{_clean(first)}.{_clean(last)}@{domain}"
        if email in taken:
            continue
        taken.add(email)
        people.append((first, last, email))
    return people
