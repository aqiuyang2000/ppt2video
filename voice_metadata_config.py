# voice_metadata_config.py
"""
音色元数据配置文件
基于 biz_voice_metadata 数据库表的真实数据
"""

# 音色数据配置
VOICE_METADATA = [
    # 中文-普通话音色
    {
        "audio_id": "Chinese (Mandarin)_Reliable_Executive",
        "voice_name": "沉稳高管",
        "voice_en_name": "Reliable Executive",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "中年",
        "age_en_tag": "Middle Age",
        "style_tag": "稳重",
        "style_en_tag": "Steady",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位沉稳可靠的中年男性高管声音，标准普通话，传递出值得信赖的感觉。",
        "description_en": "A steady and reliable middle-aged male executive voice in Standard Mandarin, conveying trustworthiness.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939828702964727-/hailuo-audio-25eb48c50a3b58c5b35a768da95d19c8.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Lyrical_Voice",
        "voice_name": "抒情男声",
        "voice_en_name": "Lyrical Voice",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "磁性",
        "style_en_tag": "Mellow",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "Mellow",
        "description_en": "A mellow and lyrical adult male voice in Standard Mandarin, smooth and expressive.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939836918602572-/hailuo-audio-aab5a44d96e8d5e364111b893e51fc3e.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_News_Anchor",
        "voice_name": "新闻女声",
        "voice_en_name": "News Anchor",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "中年",
        "age_en_tag": "Middle Age",
        "style_tag": "播音腔",
        "style_en_tag": "Broadcaster-like",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位专业、播音腔的中年女性新闻主播，标准普通话。",
        "description_en": "A professional, broadcaster-like middle-aged female news anchor in Standard Mandarin.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939837404521410-/hailuo-audio-8c441f895ef46207b31ee1818b3c0bdf.mp3",
    },
    {
        "audio_id": "hunyin_6",
        "voice_name": "舒朗男声",
        "voice_en_name": "Refreshing Young Man",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "开朗",
        "style_en_tag": "Cheerful",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位开朗洁新的青年男性声音，标准普通话，听起来阳光积极。",
        "description_en": "A cheerful and refreshing adult male voice in Standard Mandarin, bright and positive.",
        "preview_url": "https://filecdn.minimax.chat/public/2984b933-6437-4cc0-82a2-e992893e1539.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Mature_Woman",
        "voice_name": "傲娇御姐",
        "voice_en_name": "Mature Woman",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "妩媚",
        "style_en_tag": "Charming",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位妩媚成熟的青年御姐声音，标准普通话。",
        "description_en": "A charming and mature adult female voice in Standard Mandarin.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939835298225708-/hailuo-audio-d8196e5799c65552662fc56f38af13db.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Gentleman",
        "voice_name": "温润男声",
        "voice_en_name": "Gentleman",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "磁性",
        "style_en_tag": "Magnetic",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位温润磁性的青年男性声音，标准普通话。",
        "description_en": "A magnetic and charismatic adult male gentleman in Standard Mandarin.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939807409530648-/hailuo-audio-7f6792db55d582f5426f2df7ce642bd2.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Warm_Bestie",
        "voice_name": "温暖闺蜜",
        "voice_en_name": "Warm Bestie",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "清脆",
        "style_en_tag": "Crisp",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位温暖清脆的青年女性闺蜜声音，标准普通话，友好而清晰。",
        "description_en": "A warm and crisp adult female \"bestie\" voice in Standard Mandarin, friendly and clear.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939827676982824-/hailuo-audio-8e92f8bc7cdeecdfdc24163fdbf10585.mp3",
    },
    {
        "audio_id": "Chinese (Mandarin)_Sweet_Lady",
        "voice_name": "甜美女声",
        "voice_en_name": "Sweet Lady",
        "language_name": "中文-普通话",
        "language_en_name": "Chinese (Mandarin)",
        "language_code": "10000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "温柔",
        "style_en_tag": "Tender",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位温柔甜美的青年女性声音，标准普通话。",
        "description_en": "A tender and sweet adult female voice in Standard Mandarin.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939827504481402-/hailuo-audio-3304bbc66940c3d35c28475cff84ab9d.mp3",
    },

    # 中文-粤语音色
    {
        "audio_id": "Cantonese_ProfessionalHost（F)",
        "voice_name": "专业女主持",
        "voice_en_name": "Professional Female Host",
        "language_name": "中文-粤语",
        "language_en_name": "Cantonese",
        "language_code": "30000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "中性",
        "style_en_tag": "Neutral",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位中性、专业的青年女性粤语主持人声音。",
        "description_en": "A neutral and professional adult female host in Cantonese.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939828113325894-/hailuo-audio-ec20b69092d05139038c6e8c549717d7.mp3",
    },
    {
        "audio_id": "Cantonese_GentleLady",
        "voice_name": "温柔女声",
        "voice_en_name": "Gentle Lady",
        "language_name": "中文-粤语",
        "language_en_name": "Cantonese",
        "language_code": "30000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "平静",
        "style_en_tag": "Calm",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位平静温柔的青年女性粤语声音。",
        "description_en": "A calm and gentle adult female voice in Cantonese.",
        "preview_url": "https://cdn.hailuoai.com/prod/2025-01-15-19/moss-audio/voice_sample_audio/sample/1736939828295448521-/hailuo-audio-21a788ea9ce972a38ee9bbc00557becd.mp3",
    },

    # 英语音色
    {
        "audio_id": "English_radiant_girl",
        "voice_name": "阳光女孩",
        "voice_en_name": "Radiant Girl",
        "language_name": "英语",
        "language_en_name": "English",
        "language_code": "50000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Young Adult",
        "style_tag": "生动",
        "style_en_tag": "Lively",
        "accent_tag": "英语-美音",
        "accent_en_tag": "EN-US (General)",
        "description": "一位阳光活泼的青年女性声音，带通用美式口音，充满能量与活力。",
        "description_en": "A radiant and lively young adult female voice with a general American accent, full of energy and brightness.",
        "preview_url": "https://filecdn.minimax.chat/public/823ffeb8-ca44-4edd-943f-2d40360ecfab.mp3",
    },
    {
        "audio_id": "English_magnetic_voiced_man",
        "voice_name": "磁性男声",
        "voice_en_name": "Magnetic-voiced Male",
        "language_name": "英语",
        "language_en_name": "English",
        "language_code": "50000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "中年",
        "age_en_tag": "Adult",
        "style_tag": "广告",
        "style_en_tag": "Ads",
        "accent_tag": "英语-美音",
        "accent_en_tag": "EN-US (General)",
        "description": "一位富有磁性、具说服力的中年男性声音，带通用美式口音，非常适合广告和宣传。",
        "description_en": "A magnetic and persuasive adult male voice with a general American accent, ideal for advertisements and promotions.",
        "preview_url": "https://filecdn.minimax.chat/public/814fbf45-bf5a-41c4-a1d7-b6161d5c7b3d.mp3",
    },
    {
        "audio_id": "English_compelling_lady1",
        "voice_name": "权威女士",
        "voice_en_name": "Compelling Lady",
        "language_name": "英语",
        "language_en_name": "English",
        "language_code": "50000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "中年",
        "age_en_tag": "Adult",
        "style_tag": "标准",
        "style_en_tag": "Broadcast",
        "accent_tag": "英语-英音",
        "accent_en_tag": "EN-British",
        "description": "一位令人信服的成熟女性声音，带有标准的英式口音。",
        "description_en": "A compelling adult female voice with a British accent, suitable for broadcast and formal announcements. Clear and authoritative.",
        "preview_url": "https://filecdn.minimax.chat/public/1417585a-50f1-40ba-9023-1548e06f0c4a.mp3",
    },

    # 日语音色
    {
        "audio_id": "Japanese_IntellectualSenior",
        "voice_name": "知性前辈",
        "voice_en_name": "Intellectual Senior",
        "language_name": "日语",
        "language_en_name": "Japanese",
        "language_code": "100000",
        "gender_tag": "男",
        "gender_en_tag": "Male",
        "age_tag": "青年",
        "age_en_tag": "Young Adult",
        "style_tag": "成熟",
        "style_en_tag": "Mature",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位成熟知性的青年男性声音，日语标准发音。",
        "description_en": "A mature and intellectual young adult male voice in Japanese, sounding older than his age.",
        "preview_url": "",
    },
    {
        "audio_id": "Japanese_DecisivePrincess",
        "voice_name": "果断公主",
        "voice_en_name": "Decisive Princess",
        "language_name": "日语",
        "language_en_name": "Japanese",
        "language_code": "100000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "坚定",
        "style_en_tag": "Firm",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位坚定果断的青年公主声音，日语标准发音。",
        "description_en": "A firm and decisive adult princess's voice in Japanese.",
        "preview_url": "",
        "status": 1
    },

    # 韩语音色
    {
        "audio_id": "Korean_PowerfulGirl",
        "voice_name": "力量女孩",
        "voice_en_name": "Powerful Girl",
        "language_name": "韩语",
        "language_en_name": "Korean",
        "language_code": "110000",
        "gender_tag": "女",
        "gender_en_tag": "Female",
        "age_tag": "青年",
        "age_en_tag": "Adult",
        "style_tag": "质朴",
        "style_en_tag": "Rural",
        "accent_tag": "默认",
        "accent_en_tag": "Standard",
        "description": "一位充满力量的青年女性声音，韩语标准发音。",
        "description_en": "A powerful adult female voice with a rural Korean accent.",
        "preview_url": "",
        "status": 1
    }
]

# 语言分类配置
LANGUAGE_CATEGORIES = {
    "10000": {
        "name": "中文-普通话",
        "en_name": "Chinese (Mandarin)",
        "order": 1
    },
    "30000": {
        "name": "中文-粤语",
        "en_name": "Cantonese",
        "order": 2
    },
    "50000": {
        "name": "英语",
        "en_name": "English",
        "order": 3
    },
    "100000": {
        "name": "日语",
        "en_name": "Japanese",
        "order": 4
    },
    "110000": {
        "name": "韩语",
        "en_name": "Korean",
        "order": 5
    }
}

# 性别分类
GENDER_CATEGORIES = {
    "male": {
        "name": "男性",
        "en_name": "Male",
        "tags": ["男"]
    },
    "female": {
        "name": "女性", 
        "en_name": "Female",
        "tags": ["女"]
    }
}

# 年龄分类
AGE_CATEGORIES = {
    "youth": {
        "name": "少年",
        "en_name": "Youth",
        "tags": ["少年"]
    },
    "young_adult": {
        "name": "青年",
        "en_name": "Young Adult", 
        "tags": ["青年"]
    },
    "adult": {
        "name": "成年",
        "en_name": "Adult",
        "tags": ["成年"]
    },
    "middle_age": {
        "name": "中年",
        "en_name": "Middle Age",
        "tags": ["中年"]
    },
    "senior": {
        "name": "老年",
        "en_name": "Senior",
        "tags": ["老年"]
    }
}

# 风格分类
STYLE_CATEGORIES = {
    "standard": {
        "name": "标准",
        "en_name": "Standard",
        "tags": ["标准", "中性", "播音腔"]
    },
    "gentle": {
        "name": "温柔",
        "en_name": "Gentle",
        "tags": ["温柔", "温暖", "柔和", "甜美"]
    },
    "energetic": {
        "name": "活力",
        "en_name": "Energetic", 
        "tags": ["开朗", "活泼", "生动", "阳光"]
    },
    "mature": {
        "name": "成熟",
        "en_name": "Mature",
        "tags": ["稳重", "成熟", "磁性", "沉稳"]
    },
    "charming": {
        "name": "魅力",
        "en_name": "Charming",
        "tags": ["妩媚", "迷人", "魅力"]
    }
}

# 口音分类
ACCENT_CATEGORIES = {
    "standard": {
        "name": "标准",
        "en_name": "Standard",
        "tags": ["默认", "标准"]
    },
    "us": {
        "name": "美式",
        "en_name": "US",
        "tags": ["英语-美音", "EN-US (General)"]
    },
    "british": {
        "name": "英式", 
        "en_name": "British",
        "tags": ["英语-英音", "EN-British"]
    },
    "australian": {
        "name": "澳式",
        "en_name": "Australian",
        "tags": ["英语-澳洲口音", "EN-Australian"]
    },
    "southern_china": {
        "name": "南方",
        "en_name": "Southern China",
        "tags": ["中国-南方", "CN-Southern"]
    },
    "northern_china": {
        "name": "北方",
        "en_name": "Northern China", 
        "tags": ["中国-北方", "CN-Northern"]
    }
}

def get_voices_by_language(language_code=None):
    """根据语言代码获取音色列表"""
    if language_code is None:
        return VOICE_METADATA
    
    return [voice for voice in VOICE_METADATA 
            if voice["language_code"] == language_code and voice["status"] == 1]

def get_voices_by_filter(language=None, gender=None, age=None, style=None, accent=None):
    """根据多个条件筛选音色"""
    filtered_voices = [voice for voice in VOICE_METADATA]
    
    if language:
        filtered_voices = [v for v in filtered_voices if v["language_code"] == language]
    
    if gender:
        filtered_voices = [v for v in filtered_voices if v["gender_tag"] == gender]
    
    if age:
        filtered_voices = [v for v in filtered_voices if v["age_tag"] == age]
    
    if style:
        filtered_voices = [v for v in filtered_voices if v["style_tag"] == style]
    
    if accent:
        filtered_voices = [v for v in filtered_voices if v["accent_tag"] == accent]
    
    return filtered_voices

def get_voice_by_id(audio_id):
    """根据音频ID获取音色信息"""
    for voice in VOICE_METADATA:
        if voice["audio_id"] == audio_id and voice["status"] == 1:
            return voice
    return None

def get_available_languages():
    """获取可用的语言列表"""
    return sorted(LANGUAGE_CATEGORIES.items(), key=lambda x: x[1]["order"])

def get_available_filters():
    """获取所有可用的筛选选项"""
    return {
        "languages": [info["name"] for code, info in get_available_languages()],
        "genders": [info["name"] for code, info in GENDER_CATEGORIES.items()],
        "ages": [info["name"] for code, info in AGE_CATEGORIES.items()],
        "styles": [info["name"] for code, info in STYLE_CATEGORIES.items()],
        "accents": [info["name"] for code, info in ACCENT_CATEGORIES.items()]
    }