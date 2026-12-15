# tts_config_manager.py
"""
TTS配置管理器
负责保存和加载用户的TTS配置到文件
"""

import json
import os
from pathlib import Path

class TTSConfigManager:
    def __init__(self, config_file="tts_user_config.json"):
        """
        初始化配置管理器
        
        Args:
            config_file: 配置文件名
        """
        self.config_file = Path(config_file)
        self.default_config = {
            "model": "speech-2.5-hd-preview",
            "voice_id": "male-qn-qingse",
            "speed": 1.0,
            "volume": 1.0,
            "pitch": 0,
            "emotion": "auto",
            "sample_rate": 32000,
            "bitrate": 128000,
            "format": "mp3",
            "channel": 1
        }
    
    def save_config(self, config_dict):
        """
        保存配置到文件
        
        Args:
            config_dict: 要保存的配置字典
        """
        try:
            # 只保存有效的配置项
            valid_config = {}
            for key, value in config_dict.items():
                if key in self.default_config:
                    valid_config[key] = value
            
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(valid_config, f, indent=2, ensure_ascii=False)
            
            print(f"TTS配置已保存到: {self.config_file}")
            return True
            
        except Exception as e:
            print(f"保存TTS配置失败: {e}")
            return False
    
    def load_config(self):
        """
        从文件加载配置
        
        Returns:
            dict: 加载的配置字典，如果文件不存在则返回默认配置
        """
        if not self.config_file.exists():
            print("TTS配置文件不存在，使用默认配置")
            return self.default_config.copy()
        
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                saved_config = json.load(f)
            
            # 合并默认配置和保存的配置
            config = self.default_config.copy()
            config.update(saved_config)
            
            print(f"TTS配置已从文件加载: {self.config_file}")
            return config
            
        except Exception as e:
            print(f"加载TTS配置失败: {e}，使用默认配置")
            return self.default_config.copy()
    
    def reset_to_default(self):
        """
        重置为默认配置
        
        Returns:
            dict: 默认配置
        """
        try:
            if self.config_file.exists():
                self.config_file.unlink()  # 删除配置文件
                print("TTS配置文件已删除，重置为默认配置")
        except Exception as e:
            print(f"删除配置文件失败: {e}")
        
        return self.default_config.copy()
    
    def get_config_info(self):
        """
        获取配置文件信息
        
        Returns:
            dict: 配置文件信息
        """
        info = {
            "config_file": str(self.config_file.absolute()),
            "exists": self.config_file.exists(),
            "size": self.config_file.stat().st_size if self.config_file.exists() else 0
        }
        
        if self.config_file.exists():
            try:
                info["modified_time"] = self.config_file.stat().st_mtime
            except:
                info["modified_time"] = None
        
        return info

# 全局配置管理器实例
tts_config_manager = TTSConfigManager()

def save_tts_config(config_dict):
    """保存TTS配置的便捷函数"""
    return tts_config_manager.save_config(config_dict)

def load_tts_config():
    """加载TTS配置的便捷函数"""
    return tts_config_manager.load_config()

def reset_tts_config():
    """重置TTS配置的便捷函数"""
    return tts_config_manager.reset_to_default()

# 测试代码
if __name__ == "__main__":
    print("=== TTS配置管理器测试 ===")
    
    # 测试加载配置
    config = load_tts_config()
    print(f"当前配置: {config}")
    
    # 测试保存配置
    test_config = config.copy()
    test_config["speed"] = 1.5
    test_config["volume"] = 2.0
    test_config["emotion"] = "happy"
    
    print(f"保存测试配置: {test_config}")
    save_tts_config(test_config)
    
    # 测试重新加载
    reloaded_config = load_tts_config()
    print(f"重新加载的配置: {reloaded_config}")
    
    # 测试配置信息
    info = tts_config_manager.get_config_info()
    print(f"配置文件信息: {info}")