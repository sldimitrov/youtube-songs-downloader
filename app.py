"""Simple local UI for the downloader. Run it with: streamlit run app.py"""
import logging
import os
from concurrent.futures import ThreadPoolExecutor

import psutil
import streamlit as st
from pytubefix import YouTube

from main import download_single_song, get_playlist_urls


def get_song_info(url: str) -> dict:
    """Returns what the song list needs to show: url, title and thumbnail"""
    yt = YouTube(url)
    try:
        return {"url": url, "title": yt.title, "thumbnail": yt.thumbnail_url}
    except Exception as e:
        # One private or deleted video shouldn't break the whole list
        logging.error(f"Could not read song info for {url}: {e}")
        return {"url": url, "title": f"Unavailable: {url}", "thumbnail": None}


def load_songs(playlist_url: str) -> list:
    # dict.fromkeys removes duplicates but keeps the playlist order
    urls = list(dict.fromkeys(get_playlist_urls(playlist_url)))

    # Each title is a separate request, so fetch a few at the same time
    with ThreadPoolExecutor(max_workers=5) as executor:
        return list(executor.map(get_song_info, urls))


def show_song_list(songs: list) -> list:
    """Draws one row per song and returns the ticked ones"""
    selected = []
    for song in songs:
        image_column, checkbox_column = st.columns([1, 5], vertical_alignment="center")
        if song["thumbnail"]:
            image_column.image(song["thumbnail"])
        if checkbox_column.checkbox(song["title"], value=True, key=song["url"]):
            selected.append(song)
    return selected


def download_songs(songs: list, output_path: str) -> None:
    process = psutil.Process(os.getpid())
    progress = st.progress(0.0)

    for number, song in enumerate(songs, start=1):
        title = song["title"]
        progress.progress((number - 1) / len(songs), text=f"Downloading {number} of {len(songs)}")
        try:
            status = download_single_song(url=song["url"], process=process, output_path=output_path)
        except Exception as e:
            logging.exception(f"Failed to download {title}")
            st.error(f"{title}: {e}", icon="❌")
        else:
            if status == "skipped":
                st.info(f"{title}: already downloaded", icon="⏭️")
            else:
                st.success(title, icon="✅")

    progress.progress(1.0, text="Finished")
    st.write(f"Songs are saved in `{os.path.abspath(output_path)}`")


logging.basicConfig(
    filename="downloader.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

st.set_page_config(page_title="YouTube to MP3", page_icon="🎵")
st.title("🎵 YouTube to MP3")

# A form lets you press Enter in the text box to submit
with st.form("playlist_form"):
    playlist_url = st.text_input("Playlist link", placeholder="https://www.youtube.com/playlist?list=...")
    load_clicked = st.form_submit_button("Load songs")

# Streamlit reruns this whole file on every click. Normal variables are lost,
# so the loaded songs are kept in st.session_state.
if load_clicked:
    st.session_state.songs = []
    try:
        with st.spinner("Loading playlist..."):
            st.session_state.songs = load_songs(playlist_url.strip())
    except ValueError as e:
        st.error(str(e))

songs = st.session_state.get("songs", [])
if songs:
    selected_songs = show_song_list(songs)
    output_folder = st.text_input("Save to folder", value="./downloaded_songs").strip()

    can_download = bool(selected_songs and output_folder)
    if st.button(f"Download {len(selected_songs)} songs", type="primary", disabled=not can_download):
        download_songs(selected_songs, output_folder)
