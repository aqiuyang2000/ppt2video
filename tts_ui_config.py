# tts_ui_config_new.py
"""
TTS界面配置文件 - 使用独立音色配置
定义MiniMax TTS API参数的界面控件配置
"""

from voice_metadata_config import (
    VOICE_METADATA, LANGUAGE_CATEGORIES, GENDER_CATEGORIES, 
    AGE_CATEGORIES, STYLE_CATEGORIES, ACCENT_CATEGORIES,
    get_voices_by_language, get_available_languages, get_available_filters
)

def _build_voice_selector_config():
    """构建音色选择器配置"""
    # 获取所有可用的筛选选项
    filters_data = get_available_filters()
    
    # 构建筛选器配置
    filters = {
        "language": {
            "label": "语言",
            "options": filters_data["languages"]  # 这已经是列表了
        },
        "gender": {
            "label": "性别",
            "options": filters_data["genders"]  # 提取键
        },
        "age": {
            "label": "年龄",
            "options": filters_data["ages"]  # 提取键
        },
        "style": {
            "label": "风格",
            "options": filters_data["styles"]  # 提取键
        },
        "accent": {
            "label": "口音",
            "options": filters_data["accents"]  # 提取键
        }
    }
    
    # 构建音色列表（将标签映射为筛选项名称，确保筛选生效）
    def _map_tag_to_name(categories, tag):
        for key, info in categories.items():
            if tag in info.get("tags", []):
                return info.get("name", tag)
        return tag

    voices = []
    for voice in VOICE_METADATA:
        voices.append({
            "value": voice["audio_id"],
            "label": voice["voice_name"],
            "language": voice["language_name"],  # 已与筛选名称一致
            "accent": _map_tag_to_name(ACCENT_CATEGORIES, voice.get("accent_tag", "")),
            "gender": _map_tag_to_name(GENDER_CATEGORIES, voice.get("gender_tag", "")),
            "age": _map_tag_to_name(AGE_CATEGORIES, voice.get("age_tag", "")),
            "style": _map_tag_to_name(STYLE_CATEGORIES, voice.get("style_tag", "")),
            "description": voice.get("description", ""),
            "preview_url": voice.get("preview_url", "")
        })
    
    return {
        "type": "voice_selector",
        "label": "音色选择",
        "default": "Chinese (Mandarin)_Reliable_Executive",  # 默认使用沉稳高管
        "filters": filters,
        "voices": voices,
        "description": "选择合适的音色，可按语言、性别等筛选"
    }

# MiniMax TTS 界面配置
TTS_UI_CONFIG = {
    # 模型选择 - 下拉选择
    "model": {
        "type": "dropdown",
        "label": "模型选择",
        "default": "speech-2.5-hd-preview",
        "options": [
            {"value": "speech-2.5-hd-preview", "label": "Speech 2.5 HD Preview (推荐)"},
            {"value": "speech-2.5-turbo-preview", "label": "speech-2.5-turbo-preview"},
            {"value": "speech-02-hd", "label": "speech-02-hd"},
            {"value": "speech-02-turbo", "label": "speech-02-turbo"},
            {"value": "speech-01-hd", "label": "speech-01-hd"},
            {"value": "speech-01-turbo", "label": "speech-02-turbo"}
        ],
        "description": "选择TTS模型版本，HD Preview版本质量最高"
    },
    
    # 音色选择 - 使用独立配置文件的数据
    "voice_id": _build_voice_selector_config(),
    
    # 语速 - 滑动条
    "speed": {
        "type": "slider",
        "label": "语速",
        "default": 1.0,
        "min": 0.5,
        "max": 2.0,
        "step": 0.01,
        "unit": "倍",
        "description": "调整语音播放速度，1.0为正常速度"
    },
    
    # 音量 - 滑动条
    "volume": {
        "type": "slider",
        "label": "音量",
        "default": 1.0,
        "min": 0.1,
        "max": 10.0,
        "step": 0.01,
        "unit": "",
        "description": "调整音频音量大小，1.0为标准音量"
    },
    
    # 声调 - 滑动条
    "pitch": {
        "type": "slider",
        "label": "声调",
        "default": 0,
        "min": -12,
        "max": 12,
        "step": 1,
        "unit": "半音",
        "description": "调整音调高低，0为原始音调"
    },
    
    # 情绪 - 下拉选择
    "emotion": {
        "type": "dropdown",
        "label": "情绪",
        "default": "auto",
        "options": [
            {"value": "auto", "label": "自动 🤖"},
            {"value": "happy", "label": "开心 😊"},
            {"value": "sad", "label": "悲伤 😢"},
            {"value": "angry", "label": "愤怒 😠"},
            {"value": "fearful", "label": "恐惧 😨"},
            {"value": "disgusted", "label": "厌恶 🤢"},
            {"value": "surprised", "label": "惊讶 😲"},
            {"value": "neutral", "label": "中性 😐"}
        ],
        "description": "选择语音的情感色彩，自动模式会根据文本内容智能选择"
    },
    
    # 声道 - 开关切换
    "channel": {
        "type": "toggle",
        "label": "声道",
        "default": 1,
        "options": [
            {"value": 1, "label": "单声道"},
            {"value": 2, "label": "双声道"}
        ],
        "description": "选择音频声道模式"
    },
    
    # 采样率 - 下拉选择
    "sample_rate": {
        "type": "dropdown",
        "label": "采样率",
        "default": 32000,
        "options": [
            {"value": 8000, "label": "8kHz (电话级)"},
            {"value": 16000, "label": "16kHz (标准质量)"},
            {"value": 22050, "label": "22.05kHz (兼容常见采样)"},
            {"value": 24000, "label": "24kHz (高质量)"},
            {"value": 32000, "label": "32kHz (超高质量)"},
            {"value": 44100, "label": "44.1kHz (CD标准)"}
        ],
        "unit": "Hz",
        "description": "音频采样率，越高质量越好但文件越大"
    },
    
    # 比特率 - 下拉选择
    "bitrate": {
        "type": "dropdown",
        "label": "比特率",
        "default": 128000,
        "options": [
            {"value": 32000, "label": "32kbps (超省空间)"},
            {"value": 64000, "label": "64kbps (节省空间)"},
            {"value": 128000, "label": "128kbps (标准质量)"},
            {"value": 256000, "label": "256kbps (高质量)"}
        ],
        "unit": "bps",
        "description": "音频比特率，影响音质和文件大小"
    },
    
    # 音频格式 - 下拉选择
    "format": {
        "type": "dropdown",
        "label": "音频格式",
        "default": "mp3",
        "options": [
            {"value": "mp3", "label": "MP3 (通用格式)"},
            {"value": "wav", "label": "WAV (无损格式)"},
            {"value": "flac", "label": "FLAC (无损压缩)"}
        ],
        "description": "选择输出音频格式"
    }
}

# 界面布局配置
TTS_UI_LAYOUT = {
    "sections": [
        {
            "title": "基础设置",
            "fields": ["model", "voice_id"]
        },
        {
            "title": "语音调节",
            "fields": ["speed", "volume", "pitch", "emotion"]
        },
        {
            "title": "音频质量",
            "fields": ["sample_rate", "bitrate", "format", "channel"]
        }
    ]
}

# 预设配置 - 使用真实音色ID
TTS_PRESETS = {
    "高质量": {
        "model": "speech-2.5-hd-preview",
        "voice_id": "Chinese (Mandarin)_Reliable_Executive",
        "sample_rate": 32000,
        "bitrate": 256000,
        "format": "mp3",
        "channel": 2
    },
    "标准质量": {
        "model": "speech-2.5-hd-preview",
        "voice_id": "Chinese (Mandarin)_Reliable_Executive",
        "sample_rate": 24000,
        "bitrate": 128000,
        "format": "mp3",
        "channel": 1
    },
    "节省空间": {
        "model": "speech-2.0",
        "voice_id": "Chinese (Mandarin)_Reliable_Executive",
        "sample_rate": 16000,
        "bitrate": 64000,
        "format": "mp3",
        "channel": 1
    },
    "播客模式": {
        "voice_id": "Chinese (Mandarin)_Reliable_Executive",
        "speed": 1.1,
        "volume": 1.2,
        "emotion": "neutral",
        "sample_rate": 24000,
        "bitrate": 128000
    },
    "有声书模式": {
        "voice_id": "Chinese (Mandarin)_Gentle_Female",
        "speed": 0.9,
        "volume": 1.0,
        "emotion": "neutral",
        "sample_rate": 24000,
        "bitrate": 128000
    },
    "新闻播报": {
        "voice_id": "Chinese (Mandarin)_News_Anchor",
        "speed": 1.0,
        "volume": 1.1,
        "emotion": "neutral",
        "sample_rate": 24000,
        "bitrate": 128000
    }
}

def get_ui_config():
    """获取TTS界面配置"""
    return TTS_UI_CONFIG

def get_layout_config():
    """获取界面布局配置"""
    return TTS_UI_LAYOUT

def get_presets():
    """获取预设配置"""
    return TTS_PRESETS

def get_voice_by_id(voice_id):
    """根据音色ID获取音色信息"""
    for voice in VOICE_METADATA:
        if voice["audio_id"] == voice_id:
            return voice
    return None

def get_voices_by_filter(**filters):
    """根据筛选条件获取音色列表"""
    filtered_voices = []
    for voice in VOICE_METADATA:
        if voice["status"] != 1:  # 跳过未启用的音色
            continue
            
        match = True
        for key, value in filters.items():
            if key == "language" and voice["language_name"] != value:
                match = False
                break
            elif key == "gender" and voice["gender_tag"] != value:
                match = False
                break
            elif key == "age" and voice["age_tag"] != value:
                match = False
                break
            elif key == "style" and voice["style_tag"] != value:
                match = False
                break
            elif key == "accent" and voice["accent_tag"] != value:
                match = False
                break
        
        if match:
            filtered_voices.append(voice)
    
    return filtered_voices

def validate_config(config_dict):
    """验证配置参数是否有效"""
    errors = []
    
    for key, value in config_dict.items():
        if key in TTS_UI_CONFIG:
            ui_config = TTS_UI_CONFIG[key]
            
            # 检查滑动条范围
            if ui_config["type"] == "slider":
                if value < ui_config["min"] or value > ui_config["max"]:
                    errors.append(f"{ui_config['label']} 值 {value} 超出范围 [{ui_config['min']}, {ui_config['max']}]")
            
            # 检查下拉选择值
            elif ui_config["type"] == "dropdown":
                valid_values = [opt["value"] for opt in ui_config["options"]]
                if value not in valid_values:
                    errors.append(f"{ui_config['label']} 值 '{value}' 不在有效选项中: {valid_values}")
            
            # 检查音色选择
            elif ui_config["type"] == "voice_selector":
                if not get_voice_by_id(value):
                    errors.append(f"音色ID '{value}' 不存在")
    
    return errors

# 示例使用
if __name__ == "__main__":
    import json
    
    print("=== 可用音色数量 ===")
    print(f"总计: {len([v for v in VOICE_METADATA if v['status'] == 1])} 个音色")
    
    print("\n=== 按语言分组 ===")
    languages = get_available_languages()
    for lang in languages:
        voices = get_voices_by_language(lang)
        print(f"{lang}: {len(voices)} 个音色")
    
    print("\n=== 预设配置 ===")
    print(json.dumps(TTS_PRESETS, indent=2, ensure_ascii=False))