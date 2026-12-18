"""User login.

The users table is copied from the Finnish database to all countries,
so a user can log in against any country's database.

If the leader is down, the login is checked from the follower.
"""
import bcrypt
from psycopg.rows import dict_row
from backend.db_connections import get_connection


def login(email, password, country="FI"):
    """Checks the email and password of a user.

    The password is compared to the stored bcrypt hash: bcrypt hashes the
    given password with the same salt and compares the results.

    Args:
        email: the user's email address.
        password: the password the user typed.
        country: the database to log in against (default "FI").
            Any country works, because the users table is replicated.

    Returns:
        The user as a dictionary (user_id, name, email, country, role),
        or None if the email does not exist or the password is wrong.
    """
    with get_connection(country, allow_follower=True) as connection:
        cursor = connection.cursor(row_factory=dict_row)

        find_user = """
        SELECT user_id, name, email, country, role, password_hash
        FROM users
        WHERE email = %s
        """
        cursor.execute(find_user, [email.strip().lower()])
        user_row = cursor.fetchone()

    if user_row is None:
        return None

    password_is_correct = bcrypt.checkpw(
        password.encode(), user_row["password_hash"].encode())

    if not password_is_correct:
        return None

    user = {
        "user_id": user_row["user_id"],
        "name": user_row["name"],
        "email": user_row["email"],
        "country": user_row["country"],
        "role": user_row["role"],
    }
    return user


if __name__ == "__main__":
    # Test 1: correct email and password should return the user.
    user = login("ingrid.solberg@example.com", "salasana123")
    print(f"Test 1: {user}")


    # Test 2: wrong password should return None.
    user = login("ingrid.solberg@example.com", "wrong_password")
    print(f"Test 2 (wrong password): {user}")


    # Test 3: unknown email should return None.
    user = login("nobody@example.com", "salasana123")
    print(f"Test 3 (unknown email): {user}")


    # Test 4: the same user can log in against the Norwegian database,
    # because the users table is replicated from Finland.
    user = login("ingrid.solberg@example.com", "salasana123", country="NO")
    print(f"Test 4 (NO database): {user}")