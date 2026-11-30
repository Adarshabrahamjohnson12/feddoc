Claim certificate extraction — Windows 11 x64

1. Extract the whole ZIP to a local folder. Keep the files together.
2. Double-click "Start Claim Portal.cmd".
3. Open http://127.0.0.1:8501 in your browser. Keep the command window open.
4. To stop the app, close the command window or press Ctrl+C in it.

The launcher uses its bundled Python and Tesseract executables. It requires
no Python, pip, Tesseract, or Git installation and makes no dependency
downloads. Streamlit listens only on the local machine and usage statistics
are disabled. Use your company's approved transfer channel and follow its
application execution controls.

The bundle contains the application source, Python 3.12.10 x64, the pinned
Python packages, Tesseract 5.5.3 x64 and its runtime DLLs, and the English,
Marathi, Tamil and Malayalam OCR language data. Certificate samples are
not bundled.

Runtime sources
Python: https://www.python.org/downloads/release/python-31210/
Python packages: https://pypi.org/
Tesseract: https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.3
OCR data: Tesseract language data copied from the development environment
