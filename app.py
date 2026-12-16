"""NordTix user interface (Streamlit).

Run from the project root, with the .env variables loaded:
    streamlit run app.py

Scenario 1: browse events from one or several countries.
Scenario 2: log in, choose tickets, reserve them and pay (confirm the order).

Streamlit runs this whole file again from top to bottom every time the user
clicks or types something. Values that must be remembered between these
reruns are kept in st.session_state.
"""
import time
import psycopg
from datetime import datetime, timedelta
import streamlit as st
from backend.auth import login
from backend.events import browse_events, get_ticket_types, get_seats
from backend.orders import (reserve_seats, reserve_standing, confirm_order,
                            SeatUnavailableError, TicketsUnavailableError,
                            OrderNotPendingError)


COUNTRIES = ["FI", "SE", "NO"]
EVENT_TYPES = ["All", "concert", "festival", "play"]
MAX_TICKETS_PER_ORDER = 6


def init_session_state():
    """Creates the values that must be remembered between reruns."""
    defaults = {
        "user": None,            # logged-in user (dictionary) or None for a guest
        "selected_event": None,  # event whose tickets are shown, or None
        "order": None,           # pending order waiting for payment, or None
        "message": None,         # success message shown on the events page
    }
    for key in defaults:
        if key not in st.session_state:
            st.session_state[key] = defaults[key]


def show_database_down_message(country):
    """Shows a message when the leader database of a country cannot be reached."""
    st.error(f"Ticket sales in {country} are temporarily unavailable, because the "
             f"{country} leader database cannot be reached. Browsing still works.")


def show_sidebar():
    """Shows the location selector and the login form or the logged-in user."""
    st.sidebar.title("🎫 NordTix")
    location = st.sidebar.selectbox("Your location (nearest server)", COUNTRIES,
                                    disabled=st.session_state.user is not None)

    if st.session_state.user is None:
        st.sidebar.subheader("Log in")
        email = st.sidebar.text_input("Email")
        password = st.sidebar.text_input("Password", type="password")
        if st.sidebar.button("Log in"):
            user = login(email, password, country=location)
            if user is None:
                st.sidebar.error("Wrong email or password")
            else:
                user["login_database"] = location
                st.session_state.user = user
                st.rerun()
        st.sidebar.caption("Guests can browse events, but buying needs an account.")
    else:
        user = st.session_state.user
        st.sidebar.write(f"Logged in as **{user['name']}**")
        st.sidebar.caption(f"Role: {user['role']} · Home country: {user['country']} · "
                           f"Logged in via the {user['login_database']} database")
        if st.sidebar.button("Log out"):
            st.session_state.user = None
            st.session_state.order = None
            st.rerun()


def show_browse_page():
    """Scenario 1: browse events from the selected countries' databases."""
    st.title("Events")

    if st.session_state.message is not None:
        st.success(st.session_state.message)
        st.session_state.message = None

    if st.session_state.user is None:
        default_countries = COUNTRIES
    else:
        default_countries = [st.session_state.user["country"]]

    countries = st.multiselect("Countries", COUNTRIES, default=default_countries)
    column_search, column_type = st.columns(2)
    search_text = column_search.text_input("Search by name")
    event_type = column_type.selectbox("Type", EVENT_TYPES)

    if not countries:
        st.info("Choose at least one country.")
        return

    if event_type == "All":
        event_type = None

    start_time = time.perf_counter()
    events = browse_events(countries, search_text, event_type)
    elapsed_ms = (time.perf_counter() - start_time) * 1000
    st.caption(f"{len(events)} events from {len(countries)} database(s), "
               f"queried in parallel in {elapsed_ms:.0f} ms")

    for event in events:
        with st.container(border=True):
            column_info, column_button = st.columns([4, 1])
            column_info.markdown(f"**{event['name']}**")
            column_info.caption(f"{event['country']} · {event['venue']} · "
                                f"{event['starts_at'].strftime('%d.%m.%Y %H:%M')} · "
                                f"{event['type']} · from {event['min_price']:.2f} €")
            button_key = f"view_{event['country']}_{event['event_id']}"
            if column_button.button("View tickets", key=button_key):
                st.session_state.selected_event = event
                st.rerun()


def show_event_page():
    """Shows the ticket types of the selected event and the purchase form."""
    event = st.session_state.selected_event

    if st.button("← Back to events"):
        st.session_state.selected_event = None
        st.rerun()

    st.title(event["name"])
    st.caption(f"{event['country']} · {event['venue']} · "
               f"{event['starts_at'].strftime('%d.%m.%Y %H:%M')} · {event['type']}")

    # Ticket types come from the leader, so show a message if it is down
    try:
        ticket_types = get_ticket_types(event["country"], event["event_id"])
    except psycopg.OperationalError:
        show_database_down_message(event["country"])
        return

    st.subheader("Ticket types")
    for ticket_type in ticket_types:
        if ticket_type["is_seated"]:
            kind = "seated"
        else:
            kind = "standing"
        st.write(f"**{ticket_type['name']}** – {ticket_type['price']:.2f} € · "
                 f"{kind} · {ticket_type['available']} left")

    user = st.session_state.user
    if user is None:
        st.info("Log in to buy tickets.")
        return
    if user["role"] != "customer":
        st.info("Only customers can buy tickets.")
        return

    st.subheader("Buy tickets")
    ticket_type_names = []
    for ticket_type in ticket_types:
        ticket_type_names.append(ticket_type["name"])
    chosen_name = st.radio("Ticket type", ticket_type_names, horizontal=True)

    chosen_ticket_type = None
    for ticket_type in ticket_types:
        if ticket_type["name"] == chosen_name:
            chosen_ticket_type = ticket_type

    if chosen_ticket_type["available"] == 0:
        st.warning("This ticket type is sold out.")
        return

    if chosen_ticket_type["is_seated"]:
        show_seat_selection(event, chosen_ticket_type)
    else:
        show_standing_selection(event, chosen_ticket_type)


def draw_seat_map(seats):
    """Draws the seats row by row: green = free, red = reserved or sold."""
    rows = {}
    for seat in seats:
        row_name = seat["label"].split(",")[0]   # "Row 5, seat 12" -> "Row 5"
        if row_name not in rows:
            rows[row_name] = ""
        if seat["is_taken"]:
            rows[row_name] = rows[row_name] + "🟥"
        else:
            rows[row_name] = rows[row_name] + "🟩"

    lines = []
    for row_name in rows:
        lines.append(f"{row_name:>7}  {rows[row_name]}")
    st.text("\n".join(lines))
    st.caption("🟩 free   🟥 reserved or sold")


def show_seat_selection(event, ticket_type):
    """Lets the customer choose free seats and reserves them."""
    seats = get_seats(event["country"], ticket_type["ticket_type_id"])
    draw_seat_map(seats)

    seat_labels = {}
    free_seat_ids = []
    for seat in seats:
        seat_labels[seat["seat_id"]] = seat["label"]
        if not seat["is_taken"]:
            free_seat_ids.append(seat["seat_id"])

    def get_seat_label(seat_id):
        """Returns the text shown for a seat in the seat list."""
        return seat_labels[seat_id]

    selected_seat_ids = st.multiselect("Choose seats", free_seat_ids,
                                       format_func=get_seat_label,
                                       max_selections=MAX_TICKETS_PER_ORDER)
    total_price = ticket_type["price"] * len(selected_seat_ids)
    st.write(f"Total: **{total_price:.2f} €**")

    if st.button("Continue to payment", disabled=len(selected_seat_ids) == 0):
        try:
            order_id = reserve_seats(event["country"], st.session_state.user["user_id"],
                                     ticket_type["ticket_type_id"], selected_seat_ids)
        except SeatUnavailableError as error:
            st.error(f"Someone was faster: {error}. Please choose other seats.")
            return
        except psycopg.OperationalError:
            show_database_down_message(event["country"])
            return

        selected_labels = []
        for seat_id in sorted(selected_seat_ids):
            selected_labels.append(seat_labels[seat_id])
        save_order(event, ticket_type, order_id, len(selected_seat_ids),
                   "; ".join(selected_labels))
        st.rerun()


def show_standing_selection(event, ticket_type):
    """Lets the customer choose the number of standing tickets and reserves them."""
    max_count = min(MAX_TICKETS_PER_ORDER, ticket_type["available"])
    ticket_count = st.number_input("Number of tickets", min_value=1,
                                   max_value=max_count, value=1, step=1)
    total_price = ticket_type["price"] * ticket_count
    st.write(f"Total: **{total_price:.2f} €**")

    if st.button("Continue to payment"):
        try:
            order_id = reserve_standing(event["country"], st.session_state.user["user_id"],
                                        ticket_type["ticket_type_id"], int(ticket_count))
        except TicketsUnavailableError as error:
            st.error(f"Not enough tickets: {error}")
            return
        except psycopg.OperationalError:
            show_database_down_message(event["country"])
            return

        save_order(event, ticket_type, order_id, int(ticket_count), None)
        st.rerun()


def save_order(event, ticket_type, order_id, ticket_count, seat_text):
    """Remembers the pending order, so that the payment page can be shown."""
    st.session_state.order = {
        "order_id": order_id,
        "country": event["country"],
        "event_name": event["name"],
        "ticket_type_name": ticket_type["name"],
        "ticket_count": ticket_count,
        "seats": seat_text,
        "total_price": ticket_type["price"] * ticket_count,
        "reserved_until": datetime.now() + timedelta(minutes=10),
        "expired": False,
    }


def show_payment_page():
    """Shows the pending order and confirms it when the customer pays."""
    order = st.session_state.order
    st.title("Payment")

    if order["expired"]:
        st.error("Your reservation has expired. Please choose your tickets again.")
        if st.button("Choose tickets again"):
            st.session_state.order = None
            st.rerun()
        return

    with st.container(border=True):
        st.write(f"**Order {order['order_id']}** · {order['event_name']}")
        st.write(f"{order['ticket_count']} × {order['ticket_type_name']}")
        if order["seats"] is not None:
            st.write(f"Seats: {order['seats']}")
        st.write(f"Total: **{order['total_price']:.2f} €**")

    st.caption(f"Your tickets are reserved until {order['reserved_until'].strftime('%H:%M')}.")
    st.caption("The payment is simulated. In the real service an external "
               "payment provider handles it.")

    column_pay, column_cancel = st.columns(2)
    if column_pay.button("Pay", type="primary"):
        try:
            confirm_order(order["country"], order["order_id"])
        except OrderNotPendingError:
            st.session_state.order["expired"] = True
            st.rerun()
        except psycopg.OperationalError:
            show_database_down_message(order["country"])
            return
        st.session_state.message = (f"Payment successful! Order {order['order_id']} "
                                    f"is confirmed.")
        st.session_state.order = None
        st.session_state.selected_event = None
        st.rerun()

    if column_cancel.button("Cancel"):
        st.session_state.order = None
        st.rerun()


st.set_page_config(page_title="NordTix", page_icon="🎫")
init_session_state()
show_sidebar()

if st.session_state.order is not None:
    show_payment_page()
elif st.session_state.selected_event is not None:
    show_event_page()
else:
    show_browse_page()