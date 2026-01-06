# Create this file: src/utils/alert_id_extractor.py

import json
from typing import Optional, Dict, Any

class AlertIDExtractor:
    """Extract unique alert identifiers from Kafka messages"""
    
    ID_FIELDS = [
        "kibanaalertuuid",
        "kibana.alert.uuid",
        "esid",
        "_id",
    ]
    
    @staticmethod
    def extract_alert_id(payload: str) -> Optional[str]:
        """Extract alert UUID from raw JSON string"""
        try:
            data = json.loads(payload)
            
            for field in AlertIDExtractor.ID_FIELDS:
                alert_id = AlertIDExtractor._get_nested_field(data, field)
                if alert_id:
                    return str(alert_id)
            
            return None
            
        except Exception:
            return None
    
    @staticmethod
    def _get_nested_field(data: Dict[str, Any], field_path: str) -> Optional[str]:
        """Get nested field value using dot notation"""
        try:
            if '.' in field_path:
                parts = field_path.split('.')
                value = data
                for part in parts:
                    if isinstance(value, dict):
                        value = value.get(part)
                    else:
                        return None
                return value if value else None
            
            return data.get(field_path)
            
        except (KeyError, TypeError, AttributeError):
            return None
