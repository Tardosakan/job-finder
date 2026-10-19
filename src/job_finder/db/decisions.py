"""The user's swipes: a decision per profile and posting, with a ranking snapshot."""

import sqlite3


def decided_posting_ids(conn: sqlite3.Connection, profile_id: int) -> set[int]:
    return {
        row[0]
        for row in conn.execute(
            "SELECT posting_id FROM decisions WHERE profile_id = ?", (profile_id,)
        )
    }
