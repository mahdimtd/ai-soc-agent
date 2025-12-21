# Create a new file called alert_cleaner.py
import json
from typing import Any, Dict

def clean_empty_fields(data: Any) -> Any:
    """Remove empty/null fields recursively"""
    if isinstance(data, dict):
        cleaned = {}
        for key, value in data.items():
            cleaned_value = clean_empty_fields(value)
            
            if cleaned_value is not None and \
               cleaned_value != "" and \
               cleaned_value != [] and \
               cleaned_value != {}:
                cleaned[key] = cleaned_value
        
        return cleaned
    
    elif isinstance(data, list):
        cleaned = []
        for item in data:
            cleaned_item = clean_empty_fields(item)
            
            if cleaned_item is not None and \
               cleaned_item != "" and \
               cleaned_item != [] and \
               cleaned_item != {}:
                cleaned.append(cleaned_item)
        
        return cleaned
    
    else:
        return data

def prepare_alert_for_agent(raw_alert: Dict) -> str:
    """Prepare alert by cleaning and converting to JSON"""
    cleaned_alert = clean_empty_fields(raw_alert)
    return json.dumps(cleaned_alert, separators=(',', ':'), ensure_ascii=False)