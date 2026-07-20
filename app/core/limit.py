

from datetime import datetime
import os
import sys
import json
import time
import threading
from dotenv import load_dotenv


class EmailRateLimiter:
    _instance = None
    _initialized = False
    RATE_LIMIT_FILE = "rate_limit_data.json"
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(EmailRateLimiter, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        if not EmailRateLimiter._initialized:
            self.user_data = self._load_rate_limit_data()
            self.lock = threading.Lock()
            self.MAX_EMAILS = 5
            self.WINDOW_SECONDS = 180
            print(f"\nRate limiter initialized with: {self.MAX_EMAILS} emails per {self.WINDOW_SECONDS} seconds")
            EmailRateLimiter._initialized = True

    def _load_rate_limit_data(self):

        """Load rate limit data from the file, or initialize if not found."""
        if os.path.exists(self.RATE_LIMIT_FILE):
            with open(self.RATE_LIMIT_FILE, "r") as file:
                try:
                    return json.load(file)
                except json.JSONDecodeError:
                    print("Rate limit file corrupted, starting fresh.")
                    return {}
        return {}
    def _save_rate_limit_data(self):
        """Persist rate limit data to the file."""
        with open(self.RATE_LIMIT_FILE, "w") as file:
            json.dump(self.user_data, file, indent=4)

    def check_limit(self, user_id: str) -> dict:
        """Check if user can send email."""
        with self.lock:
            current_time = time.time()
            # Initialize or get user data
            if user_id not in self.user_data:
                self.user_data[user_id] = {
                    'timestamps': [],
                    'last_reset': current_time

                }
                print(f"New user {user_id} initialized")
            user_info = self.user_data[user_id]

            

            # Check if window has expired and reset if needed

            if current_time - user_info['last_reset'] >= self.WINDOW_SECONDS:
                user_info['timestamps'] = []
                user_info['last_reset'] = current_time

                print(f"Reset window for {user_id}")

            

            # Count current requests in window

            current_count = len(user_info['timestamps'])

            print(f"Current email count for {user_id}: {current_count}/{self.MAX_EMAILS}")

            

            # Check if limit reached

            if current_count >= self.MAX_EMAILS:
                wait_time = int(self.WINDOW_SECONDS - (current_time - user_info['last_reset']))
                print(f"Rate limit exceeded for {user_id}. Wait time: {wait_time}s")
                return {

                    'allowed': False,
                    'message': f'Rate limit exceeded. Please wait {wait_time} seconds before sending another email.',
                    'wait_time': wait_time,
                    'remaining': 0
                }

            

            # Add new timestamp and save data

            user_info['timestamps'].append(current_time)
            self._save_rate_limit_data()
            remaining = self.MAX_EMAILS - len(user_info['timestamps'])
            print(f"Request allowed for {user_id}. Remaining: {remaining}")

            

            return {
                'allowed': True,
                'message': f'Email allowed. {remaining} emails remaining in current window.',
                'remaining': remaining,
                'wait_time': 0
            }

    def get_status(self, user_id: str) -> dict:
        """Get current status for user."""
        with self.lock:
            if user_id not in self.user_data:
                return {
                    'remaining': self.MAX_EMAILS,
                    'wait_time': 0
                }

            

            current_time = time.time()
            user_info = self.user_data[user_id]
        
            if current_time - user_info['last_reset'] >= self.WINDOW_SECONDS:
                return {
                    'remaining': self.MAX_EMAILS,
                    'wait_time': 0
                }

            remaining = self.MAX_EMAILS - len(user_info['timestamps'])
            wait_time = int(self.WINDOW_SECONDS - (current_time - user_info['last_reset']))

            return {
                'remaining': remaining,
                'wait_time': wait_time

            }