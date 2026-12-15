#!/usr/bin/env python3
"""
测试 edge-tts 功能的简化脚本
用于诊断为什么在代码中无法生成音频文件
"""
import asyncio
import os
from pathlib import Path
import edge_tts

async def test_edge_tts_simple():
    """简单测试 edge-tts 功能"""
    print("=== 开始测试 edge-tts ===")
    
    # 测试文本
    text = "这部分我们为教育工作者呈现一幅人工智能在教育中应用的技术全景图。"
    voice = "zh-CN-YunxiNeural"
    
    # 输出文件路径
    output_file = Path("test_simple.mp3")
    
    try:
        print(f"正在生成音频: {text}")
        print(f"使用语音: {voice}")
        print(f"输出文件: {output_file.absolute()}")
        
        # 创建 Communicate 对象
        communicate = edge_tts.Communicate(text, voice)
        
        # 方法1: 直接保存到文件
        print("\n--- 方法1: 使用 save() 方法 ---")
        try:
            await communicate.save(str(output_file))
            if output_file.exists():
                size = output_file.stat().st_size
                print(f"✓ 成功生成文件: {output_file} (大小: {size} 字节)")
            else:
                print("✗ 文件未生成")
        except Exception as e:
            print(f"✗ save() 方法失败: {e}")
        
        # 方法2: 流式处理（类似原代码）
        print("\n--- 方法2: 使用 stream() 方法 ---")
        output_file2 = Path("test_stream.mp3")
        try:
            audio_data = b""
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_data += chunk["data"]
            
            if audio_data:
                with open(output_file2, "wb") as f:
                    f.write(audio_data)
                
                if output_file2.exists():
                    size = output_file2.stat().st_size
                    print(f"✓ 成功生成文件: {output_file2} (大小: {size} 字节)")
                else:
                    print("✗ 文件未生成")
            else:
                print("✗ 未获取到音频数据")
                
        except Exception as e:
            print(f"✗ stream() 方法失败: {e}")
            import traceback
            traceback.print_exc()
        
        # 方法3: 测试到指定目录
        print("\n--- 方法3: 测试到 test_output 目录 ---")
        test_dir = Path("test_output/audio")
        test_dir.mkdir(parents=True, exist_ok=True)
        output_file3 = test_dir / "test_method3.mp3"
        
        try:
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(str(output_file3))
            
            if output_file3.exists():
                size = output_file3.stat().st_size
                print(f"✓ 成功生成文件: {output_file3} (大小: {size} 字节)")
            else:
                print("✗ 文件未生成")
        except Exception as e:
            print(f"✗ 方法3失败: {e}")
            import traceback
            traceback.print_exc()
            
    except Exception as e:
        print(f"整体测试失败: {e}")
        import traceback
        traceback.print_exc()

async def test_original_function():
    """测试原始函数的简化版本"""
    print("\n=== 测试原始函数逻辑 ===")
    
    # 导入原始函数
    try:
        from workers.tts_worker import convert_slide_to_speech_async
        
        slide_idx = 0
        notes_text = "这部分我们为教育工作者呈现一幅人工智能在教育中应用的技术全景图。"
        base_dir = Path("test_output")
        
        def status_callback(msg):
            print(f"[状态]: {msg}")
        
        print(f"调用原始函数...")
        success = await convert_slide_to_speech_async(
            slide_idx, notes_text, base_dir, status_callback
        )
        
        print(f"原始函数返回: {success}")
        
        # 检查生成的文件
        audio_file = base_dir / "audio" / "001.mp3"
        srt_file = base_dir / "subtitles" / "001.srt"
        
        if audio_file.exists():
            size = audio_file.stat().st_size
            print(f"✓ 音频文件已生成: {audio_file} (大小: {size} 字节)")
        else:
            print("✗ 音频文件未生成")
            
        if srt_file.exists():
            size = srt_file.stat().st_size
            print(f"✓ 字幕文件已生成: {srt_file} (大小: {size} 字节)")
        else:
            print("✗ 字幕文件未生成")
            
    except Exception as e:
        print(f"原始函数测试失败: {e}")
        import traceback
        traceback.print_exc()

async def main():
    """主测试函数"""
    print("Edge-TTS 诊断测试")
    print("=" * 50)
    
    # 显示当前工作目录
    print(f"当前工作目录: {os.getcwd()}")
    
    # 测试简单功能
    await test_edge_tts_simple()
    
    # 测试原始函数
    await test_original_function()
    
    print("\n" + "=" * 50)
    print("测试完成")

if __name__ == "__main__":
    asyncio.run(main())