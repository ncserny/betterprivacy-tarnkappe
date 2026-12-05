"""Word-vector lookup: every stored word must get its own row.

Up to v0.8.2 the lookup key was hash(str). CPython hashes a str's internal buffer, which is the same for two Latin-1
letters and for the one character whose 16-bit code they spell, so "60" and "〶" shared a key and the row returned
for either depended on the sort order of that run."""
import numpy as np

from tarnkappe.features import DEFAULT_VECTORS, Vectors

vectors = Vectors()


def test_python_str_hash_collides_for_these_words():
    # the reason the key is taken of UTF-8 bytes: this holds in every process, whatever the hash seed
    assert hash("60") == hash("〶")
    assert hash("60".encode("utf-8")) != hash("〶".encode("utf-8"))


def test_two_letter_words_do_not_share_a_row_with_a_wide_character():
    z = np.load(DEFAULT_VECTORS)
    pairs = 0
    for k, lang in enumerate(vectors.langs):
        words = z[f"{lang}_words"].tobytes().decode("utf-8").split("\n")
        row = dict(zip(words, z[f"{lang}_rows"].tolist()))
        for wide in words:
            if len(wide) != 1 or not 0x100 <= ord(wide) <= 0xFFFF:
                continue
            two = chr(ord(wide) & 0xFF) + chr(ord(wide) >> 8)       # the two Latin-1 letters with the same buffer
            if two not in row:
                continue
            pairs += 1
            # exact form only: ids() would otherwise fall back to the lower-case or Capitalised form
            got = {w: int(vectors.rows[k][np.searchsorted(vectors.keys[k], hash(w.encode("utf-8")))]) for w in (wide, two)}
            assert got == {wide: row[wide], two: row[two]}, (lang, wide, two)
    assert pairs > 30          # the shipped tables hold about forty such pairs


def test_lookup_of_a_number_is_its_own_row():
    fr = vectors.langs.index("fr")
    assert vectors.ids(["60"])[0, fr] != vectors.ids(["〶"])[0, fr]
    assert vectors.ids(["60"])[0, fr] != 0
