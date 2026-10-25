import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    # Port 5000 is often reserved by Windows (Hyper-V / WinNAT), which makes
    # binding fail with error 10013. Default to 8000; override with PORT.
    app.run(debug=True, port=int(os.getenv("PORT", "8000")))
