import streamlit as st

file_path = "example.txt"


@st.cache_resource
def get_file_handler():
    # Open the file in append mode, which creates the file if it doesn't exist
    file = open(file_path, "a+")
    return file


# Use the cached file handler
file_handler = get_file_handler()

# Small demo: write a line, then read the whole file back
line = st.text_input("Write a line to the file")
if st.button("Append") and line:
    file_handler.write(line + "\n")
    file_handler.flush()  # push it to disk now, not "eventually"

file_handler.seek(0)  # "a+" starts at the end; jump to the start to read
st.text(file_handler.read())
