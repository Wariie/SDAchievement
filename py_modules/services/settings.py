"""
Settings management service
"""
import json
import os
import asyncio
import decky
from pathlib import Path
from typing import Dict, Optional


class SettingsService:
    """Handles all settings operations"""
    
    def __init__(self, settings_dir: Path):
        self.settings_dir = settings_dir
        self.settings_file = settings_dir / "settings.json"
        self.settings = {}
        self.api_key = None
        self.user_id = None
        self.test_app_id = None

    
    async def load(self) -> Dict:
        """Load plugin settings"""
        try:
            if self.settings_file.exists():
                # Use thread executor for non-blocking file read
                loop = asyncio.get_running_loop()
                
                def read_file():
                    with open(self.settings_file, 'r') as f:
                        return f.read()
                
                content = await loop.run_in_executor(None, read_file)
                self.settings = json.loads(content)
                # Extract values for easy access
                self.api_key = self.settings.get('steam_api_key')
                self.user_id = self.settings.get('steam_user_id') 
                self.test_app_id = self.settings.get('test_app_id')
                decky.logger.info(f"Settings loaded successfully - API key: {bool(self.api_key)}, User ID: {self.user_id}")
                return self.settings
            else:
                decky.logger.info("No settings file found, using defaults")
                self.settings = {}
                return {}
        except Exception as e:
            decky.logger.error(f"Failed to load settings: {e}")
            self.settings = {}
            return {}
    
    async def save(self, settings: Dict) -> bool:
        """Save plugin settings"""
        try:
            self.settings_dir.mkdir(parents=True, exist_ok=True)
            
            # Use thread executor for non-blocking file write
            loop = asyncio.get_running_loop()
            content = json.dumps(settings, indent=2)
            
            def write_file():
                # Settings hold the Steam API key: create/keep the file owner-only (0600)
                fd = os.open(self.settings_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, 'w') as f:
                    f.write(content)
                try:
                    os.chmod(self.settings_file, 0o600)
                except OSError:
                    pass
            
            await loop.run_in_executor(None, write_file)
            
            # Update internal state
            self.settings = settings
            self.api_key = settings.get('steam_api_key')
            self.user_id = settings.get('steam_user_id')
            self.test_app_id = settings.get('test_app_id')
            
            decky.logger.info(f"Settings saved successfully - API key: {bool(self.api_key)}, User ID: {self.user_id}")
            return True
        except Exception as e:
            decky.logger.error(f"Failed to save settings: {e}")
            return False

    async def update(self, **changes) -> bool:
        """Apply changes to the current settings and save them; a value of None removes the key"""
        settings = dict(self.settings or {})
        for key, value in changes.items():
            if value is None:
                settings.pop(key, None)
            else:
                settings[key] = value
        return await self.save(settings)

    def get_tracked_game(self) -> Optional[Dict]:
        """Get current tracked game"""
        return self.settings.get('tracked_game')
    
