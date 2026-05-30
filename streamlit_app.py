from datetime import date
from io import StringIO

import pandas as pd
import requests
import streamlit as st


API_BASE_URL = "http://127.0.0.1:8080"


st.set_page_config(
    page_title="Face Attendance Manager",
    page_icon="",
    layout="wide",
)


def api_get(path, timeout=5):
    try:
        response = requests.get(f"{API_BASE_URL}{path}", timeout=timeout)
        response.raise_for_status()
        return response.json(), None
    except requests.exceptions.ConnectionError:
        return None, "Không kết nối được backend FastAPI. Hãy chạy `python main.py` trước."
    except requests.exceptions.Timeout:
        return None, "Backend phản hồi quá lâu."
    except requests.exceptions.HTTPError as exc:
        return None, f"Lỗi HTTP {exc.response.status_code}: {exc.response.text}"
    except requests.exceptions.RequestException as exc:
        return None, f"Lỗi khi gọi API: {exc}"
    except ValueError:
        return None, "Backend trả về dữ liệu không phải JSON."


def check_server_status():
    data, error = api_get("/", timeout=3)
    return error is None, data, error


def get_users():
    data, error = api_get("/users")
    if error:
        return [], error
    return data.get("users", []), None


def get_today_attendance():
    data, error = api_get("/today_attendance")
    if error:
        return None, error
    return data, None


def get_attendance_by_date(selected_date):
    date_text = selected_date.strftime("%Y-%m-%d")
    data, error = api_get(f"/attendance/{date_text}")
    if error:
        return None, error
    return data, None


def records_to_dataframe(records):
    if not records:
        return pd.DataFrame(columns=["name", "user_id", "time", "event"])
    return pd.DataFrame(records)


def show_error(error):
    if error:
        st.error(error)


def dashboard_page():
    st.title("Dashboard")

    is_online, _, server_error = check_server_status()
    users, users_error = get_users()
    today_data, attendance_error = get_today_attendance()

    today_records = []
    if today_data:
        today_records = today_data.get("records", [])

    col1, col2, col3 = st.columns(3)
    col1.metric("FastAPI Server", "Online" if is_online else "Offline")
    col2.metric("Total Users", len(users) if not users_error else 0)
    col3.metric("Today Attendance", len(today_records) if not attendance_error else 0)

    if not is_online:
        show_error(server_error)

    if users_error and is_online:
        show_error(users_error)

    if attendance_error and is_online:
        show_error(attendance_error)

    st.subheader("Quick Links")
    st.markdown(f"- [Swagger UI]({API_BASE_URL}/docs)")
    st.markdown(f"- [Video Feed]({API_BASE_URL}/video_feed)")


def users_page():
    st.title("Users")

    users, error = get_users()
    if error:
        show_error(error)
        return

    if not users:
        st.info("Chưa có user nào.")
        return

    users_df = pd.DataFrame(users)
    st.dataframe(users_df, use_container_width=True)

    user_options = {
        f"{user.get('id', '')} - {user.get('name', '')}": user.get("id", "")
        for user in users
    }
    selected_label = st.selectbox("Chọn user để xem ảnh khuôn mặt", list(user_options.keys()))
    selected_user_id = user_options[selected_label]

    if selected_user_id:
        data, face_error = api_get(f"/user/{selected_user_id}/faces")
        if face_error:
            show_error(face_error)
            return

        face_images = data.get("face_images", [])
        st.subheader("Face Images")

        if not face_images:
            st.info("User này chưa có ảnh khuôn mặt.")
            return

        face_df = pd.DataFrame({"image_path": face_images})
        st.dataframe(face_df, use_container_width=True)


def register_face_page():
    st.title("Register Face")

    with st.form("register_face_form", clear_on_submit=False):
        user_id = st.text_input("User ID")
        name = st.text_input("Họ tên")
        face_images = st.file_uploader(
            "Upload ảnh khuôn mặt",
            type=["jpg", "jpeg", "png"],
            accept_multiple_files=True,
        )
        submitted = st.form_submit_button("Đăng ký")

    if not submitted:
        return

    if not user_id.strip() or not name.strip():
        st.warning("Vui lòng nhập User ID và họ tên.")
        return

    if not face_images:
        st.warning("Vui lòng upload ít nhất một ảnh khuôn mặt.")
        return

    files = []
    for image in face_images:
        files.append(
            (
                "face_images",
                (image.name, image.getvalue(), image.type or "application/octet-stream"),
            )
        )

    data = {
        "user_id": user_id.strip(),
        "name": name.strip(),
    }

    try:
        response = requests.post(
            f"{API_BASE_URL}/register_face",
            data=data,
            files=files,
            timeout=60,
        )
    except requests.exceptions.ConnectionError:
        st.error("Không kết nối được backend FastAPI. Hãy chạy `python main.py` trước.")
        return
    except requests.exceptions.Timeout:
        st.error("Backend xử lý quá lâu. Hãy thử lại với ít ảnh hơn.")
        return
    except requests.exceptions.RequestException as exc:
        st.error(f"Lỗi khi gửi request: {exc}")
        return

    try:
        result = response.json()
    except ValueError:
        result = {"raw_response": response.text}

    if response.ok:
        st.success("Đăng ký thành công.")
        st.json(result)
    else:
        st.error("Đăng ký thất bại.")
        st.json(result)


def live_camera_page():
    st.title("Live Camera")

    is_online, _, error = check_server_status()
    if not is_online:
        show_error(error)
        return

    st.components.v1.html(
        f'<img src="{API_BASE_URL}/video_feed" width="100%">',
        height=650,
    )


def today_attendance_page():
    st.title("Today Attendance")

    if st.button("Refresh"):
        st.rerun()

    data, error = get_today_attendance()
    if error:
        show_error(error)
        return

    records = data.get("records", [])
    st.caption(f"Date: {data.get('date', '')}")

    df = records_to_dataframe(records)
    if df.empty:
        st.info("Hôm nay chưa có dữ liệu điểm danh.")
    else:
        st.dataframe(df, use_container_width=True)


def attendance_history_page():
    st.title("Attendance History")

    selected_date = st.date_input("Chọn ngày", value=date.today())

    data, error = get_attendance_by_date(selected_date)
    if error:
        show_error(error)
        return

    records = data.get("records", [])
    st.caption(f"Date: {data.get('date', selected_date.strftime('%Y-%m-%d'))}")

    df = records_to_dataframe(records)
    if df.empty:
        st.info("Không có dữ liệu điểm danh cho ngày này.")
        return

    st.dataframe(df, use_container_width=True)

    csv_buffer = StringIO()
    df.to_csv(csv_buffer, index=False)
    st.download_button(
        label="Download CSV",
        data=csv_buffer.getvalue(),
        file_name=f"attendance_{selected_date.strftime('%Y-%m-%d')}.csv",
        mime="text/csv",
    )


PAGES = {
    "Dashboard": dashboard_page,
    "Users": users_page,
    "Register Face": register_face_page,
    "Live Camera": live_camera_page,
    "Today Attendance": today_attendance_page,
    "Attendance History": attendance_history_page,
}


st.sidebar.title("Menu")
selected_page = st.sidebar.radio("Chọn chức năng", list(PAGES.keys()))
st.sidebar.divider()
st.sidebar.caption(f"API: {API_BASE_URL}")

PAGES[selected_page]()
