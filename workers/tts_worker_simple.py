# workers/tts_worker_simple.py
"""
简化版的 TTS 工作者：使用更可靠的方法处理文本转语音
"""
import asyncio
import tempfile
import os
from pathlib import Path
import edge_tts

try:
    from pydub import AudioSegment
except ImportError:
    print("错误: pydub 库未安装。请运行 'pip install pydub' 进行安装。")
    AudioSegment = None

# 项目内部模块
try:
    import config
    from utils import format_time_srt
except ImportError:
    # 如果作为独立文件运行，提供默认值
    class MockConfig:
        AUDIO_OUTPUT_SUBDIR = "audio"
        SUBTITLES_OUTPUT_SUBDIR = "subtitles"

    config = MockConfig()

    def format_time_srt(seconds: float) -> str:
        """将秒数格式化为 SRT 时间戳 (HH:MM:SS,ms)"""
        assert seconds >= 0, "non-negative timestamp expected"
        total_milliseconds = int(seconds * 1000)

        milliseconds = total_milliseconds % 1000
        total_seconds = total_milliseconds // 1000

        secs = total_seconds % 60
        total_minutes = total_seconds // 60

        mins = total_minutes % 60
        hours = total_minutes // 60

        return f"{hours:02d}:{mins:02d}:{secs:02d},{milliseconds:03d}"


async def convert_slide_to_speech_simple(
        slide_idx: int,
        notes_text: str,
        base_dir: Path,
        update_status_callback: callable = None
) -> bool:
    """
    简化版本：为单个幻灯片将备注文本转换为语音和SRT字幕文件
    使用更可靠的 save() 方法而不是复杂的流处理
    """
    if AudioSegment is None:
        error_msg = "依赖库 pydub 未找到，无法进行音频处理。"
        print(error_msg)
        if update_status_callback:
            update_status_callback(error_msg)
        return False

    output_audio_dir = base_dir / config.AUDIO_OUTPUT_SUBDIR
    output_subtitles_dir = base_dir / config.SUBTITLES_OUTPUT_SUBDIR

    stem = f"{slide_idx + 1:03d}"
    output_audio_filepath = output_audio_dir / f"{stem}.mp3"
    output_srt_filepath = output_subtitles_dir / f"{stem}.srt"

    # 如果没有备注文本，清理旧文件并报告成功
    if not notes_text.strip():
        for f in [output_audio_filepath, output_srt_filepath]:
            if f.exists():
                try:
                    f.unlink()
                    print(f"幻灯片 {slide_idx + 1}: 无备注，已删除旧文件 {f.name}。")
                except OSError as e:
                    print(f"删除旧文件 {f.name} 失败: {e}")
        return True

    try:
        output_audio_dir.mkdir(parents=True, exist_ok=True)
        output_subtitles_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        print(f"错误: 创建输出目录失败 (幻灯片 {slide_idx + 1}): {e}")
        return False

    try:
        voice = "zh-CN-YunxiNeural"
        
        # 按行分割文本
        manual_lines = [line.strip() for line in notes_text.strip().splitlines() if line.strip()]
        
        if not manual_lines:
            print(f"幻灯片 {slide_idx + 1}: 没有有效的文本行")
            return True

        all_audio_segments = []
        all_srt_blocks = []
        current_time_offset = 0.0

        print(f"幻灯片 {slide_idx + 1}: 开始处理 {len(manual_lines)} 行文本")

        for i, line_text in enumerate(manual_lines):
            print(f"幻灯片 {slide_idx + 1}: 处理行 {i + 1}/{len(manual_lines)} - '{line_text[:50]}...'")
            
            try:
                # 为每行创建临时文件
                with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as temp_file:
                    temp_path = temp_file.name

                # 生成音频
                communicate = edge_tts.Communicate(line_text, voice)
                await communicate.save(temp_path)

                # 检查文件是否生成成功
                if not os.path.exists(temp_path) or os.path.getsize(temp_path) == 0:
                    print(f"警告: 第 {i + 1} 行音频生成失败，跳过")
                    if os.path.exists(temp_path):
                        os.unlink(temp_path)
                    continue

                # 使用 pydub 加载音频并获取时长
                audio_segment = AudioSegment.from_mp3(temp_path)
                duration_seconds = len(audio_segment) / 1000.0

                # 添加到音频段列表
                all_audio_segments.append(audio_segment)

                # 生成 SRT 字幕块
                start_time = current_time_offset
                end_time = current_time_offset + duration_seconds

                srt_block_index = len(all_srt_blocks) + 1
                srt_block = (
                    f"{srt_block_index}\n"
                    f"{format_time_srt(start_time)} --> {format_time_srt(end_time)}\n"
                    f"{line_text}\n"
                )
                all_srt_blocks.append(srt_block)

                # 更新时间偏移
                current_time_offset = end_time

                print(f"  ✓ 第 {i + 1} 行处理完成 (时长: {duration_seconds:.2f}s)")

                # 清理临时文件
                os.unlink(temp_path)

            except Exception as e:
                print(f"处理第 {i + 1} 行时出错: {e}")
                if 'temp_path' in locals() and os.path.exists(temp_path):
                    os.unlink(temp_path)
                continue

        # 合并所有音频段
        if all_audio_segments:
            print(f"幻灯片 {slide_idx + 1}: 合并 {len(all_audio_segments)} 个音频段...")
            combined_audio = all_audio_segments[0]
            for segment in all_audio_segments[1:]:
                combined_audio += segment

            # 导出最终音频文件
            combined_audio.export(str(output_audio_filepath), format="mp3")
            print(f"✓ 音频文件已生成: {output_audio_filepath}")
        else:
            print(f"警告: 幻灯片 {slide_idx + 1} 没有生成任何音频段")
            return False

        # 生成 SRT 文件
        if all_srt_blocks:
            srt_content = "\n".join(all_srt_blocks)
            with open(output_srt_filepath, "w", encoding="utf-8") as srt_file:
                srt_file.write(srt_content)
            print(f"✓ 字幕文件已生成: {output_srt_filepath}")
        else:
            print(f"警告: 幻灯片 {slide_idx + 1} 没有生成任何字幕块")

        if update_status_callback:
            update_status_callback(f"幻灯片 {slide_idx + 1} 处理完成")

        return True

    except Exception as e:
        error_msg = f"错误: TTS/SRT生成失败 (幻灯片 {slide_idx + 1}): {e}"
        print(error_msg)
        if update_status_callback:
            update_status_callback(error_msg)
        return False


# 测试函数
async def test_simple_version():
    """测试简化版本"""
    print("=== 测试简化版 TTS 工作者 ===")
    
    slide_idx = 0
    notes_text = "这部分我们为教育工作者呈现一幅人工智能在教育中应用的技术全景图。"
    base_dir = Path("test_output")
    
    def status_callback(msg):
        print(f"[状态]: {msg}")
    
    success = await convert_slide_to_speech_simple(
        slide_idx, notes_text, base_dir, status_callback
    )
    
    print(f"\n测试结果: {'成功' if success else '失败'}")
    
    # 检查生成的文件
    audio_file = base_dir / "audio" / "001.mp3"
    srt_file = base_dir / "subtitles" / "001.srt"
    
    if audio_file.exists():
        size = audio_file.stat().st_size
        print(f"✓ 音频文件: {audio_file} (大小: {size} 字节)")
    else:
        print("✗ 音频文件未生成")
        
    if srt_file.exists():
        size = srt_file.stat().st_size
        print(f"✓ 字幕文件: {srt_file} (大小: {size} 字节)")
        # 显示字幕内容
        with open(srt_file, "r", encoding="utf-8") as f:
            content = f.read()
            print("字幕内容:")
            print(content)
    else:
        print("✗ 字幕文件未生成")


if __name__ == "__main__":
    asyncio.run(test_simple_version())