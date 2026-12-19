import streamlit as st

file_path = "example.txt"


@st.cache_resource
def get_file_handler():
    file = open(file_path, "a+")
    return file


file_handler = get_file_handler()

line = st.text_input("Write a line to the file")
if st.button("Append") and line:
    file_handler.write(line + "\n")
    file_handler.flush()

file_handler.seek(0)
st.text(file_handler.read())
