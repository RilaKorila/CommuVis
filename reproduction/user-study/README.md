# User study materials

These files support the experiment documented in Section 5.2 and Supplement S3. The application source comes from study revision 3fa1af2. The [stimulus manifest](materials/study-config.json) lists the 19 original image files, checksums, group assignments and trial order. The [answer key](materials/answer-key.json) reflects the practice and trial answers reported in the supplement. Participant submissions, logs, credentials and deployment configuration are excluded.

The recorded study images are under [static/assets/annotated-20261121-v3](static/assets/annotated-20261121-v3/). The built-in preview uses demonstration stimuli and saves preview submissions to a local SQLite file.

~~~bash
cd reproduction/user-study
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
~~~

The original production integration expects externally supplied Streamlit secrets for Google Sheets storage.
