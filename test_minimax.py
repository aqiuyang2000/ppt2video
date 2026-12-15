#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试 MiniMax API 的简单脚本
"""
import requests
import json
import sys

def test_minimax_api():
    api_key = "your_api_key_here"
    url = "https://api.minimaxi.com/v1/t2a_v2"
    
    # 测试文本
    test_text = "今天是不是很开心呀，当然了！"
    
    payload = {
        "model": "speech-2.5-hd-preview",
        "text": test_text,
        "stream": False,
        "voice_setting": {
            "voice_id": "male-qn-qingse",
            "speed": 1,
            "vol": 1,
            "pitch": 0,
            "emotion": "happy"
        },
        "pronunciation_dict": {
            "tone": []
        },
        "audio_setting": {
            "sample_rate": 32000,
            "bitrate": 128000,
            "format": "mp3",
            "channel": 1
        },
        "subtitle_enable": False
    }
    
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json'
    }
    
    try:
        print(f"发送请求到: {url}")
        print(f"测试文本: {test_text}")
        
        # 方法1: 使用 json 参数
        print("\n=== 方法1: 使用 json 参数 ===")
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        print(f"状态码: {response.status_code}")
        if response.status_code == 200:
            result = response.json()
            print("请求成功!")
            print(f"响应: {json.dumps(result, indent=2, ensure_ascii=False)}")
        else:
            print(f"请求失败: {response.text}")
            
    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_minimax_api()