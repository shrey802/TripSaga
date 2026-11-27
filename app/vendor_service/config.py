import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    VENDOR_NAME: str = os.getenv("VENDOR_NAME", "flight")

    @property
    def service_name(self):
        return f"{self.VENDOR_NAME.capitalize()} Vendor Service"


settings = Settings()