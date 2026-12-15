# workers/tts_worker.py
"""
后台工作者：处理文本转语音(TTS)和生成SRT字幕文件。
这个模块完全独立于UI，通过回调函数与主应用通信。
"""
import asyncio
import io
import re
import traceback
from pathlib import Path

# 第三方库
import edge_tts

try:
    from pydub import AudioSegment
except ImportError:
    print("错误: pydub 库未安装。请运行 'pip install pydub' 进行安装。")
    # 如果 pydub 未安装，后续代码会失败，这里提前给出明确提示。
    AudioSegment = None

# 项目内部模块
# 假设您有一个 config.py 和 utils.py 文件
# 如果没有，您可以直接定义这些变量和函数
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


async def convert_slide_to_speech_async(
        slide_idx: int,
        notes_text: str,
        base_dir: Path,
        update_status_callback: callable
) -> bool:
    """
    为单个幻灯片将备注文本转换为语音(MP3)和SRT字幕文件。
    [已重构 V2] 采用分块处理并精确测量每块音频时长，以确保音画同步。
    """
    if AudioSegment is None:
        # 如果 pydub 没有被成功导入，则无法继续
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
        traceback.print_exc()
        return False

    # --- [重构核心逻辑 V2：精确时长测量] ---
    try:
        voice = "zh-CN-YunxiNeural"

        manual_lines = [line.strip() for line in notes_text.strip().splitlines() if line.strip()]

        all_audio_data = b""
        all_srt_blocks = []
        # 偏移量单位改为更精确的毫秒(ms)
        total_duration_offset_ms = 0

        for i, line_text in enumerate(manual_lines):
            print(f"幻灯片 {slide_idx + 1}: 处理行 {i + 1}/{len(manual_lines)} - '{line_text[:30]}...'")
            print(line_text)
            
            # 为每行文本创建新的 Communicate 对象
            communicate = edge_tts.Communicate(line_text, voice)

            current_line_audio = b""
            current_line_boundaries = []

            try:
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        current_line_audio += chunk["data"]
                    elif chunk["type"] == "WordBoundary":
                        current_line_boundaries.append(chunk)
            except Exception as stream_error:
                print(f"流处理错误 (幻灯片 {slide_idx + 1}, 行 {i + 1}): {stream_error}")
                # 尝试使用简单的保存方法作为备选
                try:
                    import tempfile
                    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as temp_file:
                        temp_path = temp_file.name
                    
                    # 创建新的 communicate 对象用于备选方法
                    fallback_communicate = edge_tts.Communicate(line_text, voice)
                    await fallback_communicate.save(temp_path)
                    
                    # 读取生成的音频文件
                    with open(temp_path, "rb") as f:
                        current_line_audio = f.read()
                    
                    # 清理临时文件
                    import os
                    os.unlink(temp_path)
                    
                    # 对于备选方法，我们需要估算时间边界
                    # 使用 pydub 来获取音频时长
                    if current_line_audio:
                        try:
                            audio_file_like = io.BytesIO(current_line_audio)
                            audio_segment = AudioSegment.from_mp3(audio_file_like)
                            duration_ms = len(audio_segment)
                            
                            # 创建简单的时间边界（整个文本作为一个边界）
                            current_line_boundaries = [{
                                'offset': 0,  # 开始时间
                                'duration': duration_ms * 10000  # 转换为纳秒单位
                            }]
                            print(f"使用备选方法成功处理行 {i + 1}")
                        except Exception as pydub_error:
                            print(f"备选方法也失败: {pydub_error}")
                            continue
                    else:
                        continue
                        
                except Exception as fallback_error:
                    print(f"备选方法失败: {fallback_error}")
                    continue

            if not current_line_audio or not current_line_boundaries:
                print(f"警告: 幻灯片 {slide_idx + 1} 的行 '{line_text}' 未能生成音频或时间戳，已跳过。")
                continue

            all_audio_data += current_line_audio

            # 使用 pydub 精确测量当前音频块的物理时长
            try:
                audio_file_like = io.BytesIO(current_line_audio)
                audio_segment = AudioSegment.from_mp3(audio_file_like)
                current_line_duration_ms = len(audio_segment)
            except Exception as pydub_error:
                print(f"Pydub 错误: 无法解析第 {i + 1} 行的音频，跳过此行。错误: {pydub_error}")
                continue

            # 基于毫秒偏移量重新计算时间戳
            line_start_offset_ms = current_line_boundaries[0]['offset'] / 10000  # 10^7 ns -> 10^4 us -> 1 ms
            line_end_offset_ms = (current_line_boundaries[-1]['offset'] + current_line_boundaries[-1][
                'duration']) / 10000

            adjusted_start_s = (line_start_offset_ms + total_duration_offset_ms) / 1000
            adjusted_end_s = (line_end_offset_ms + total_duration_offset_ms) / 1000

            srt_block_index = len(all_srt_blocks) + 1
            all_srt_blocks.append(
                f"{srt_block_index}\n"
                f"{format_time_srt(adjusted_start_s)} --> {format_time_srt(adjusted_end_s)}\n"
                f"{line_text}\n"
            )

            # 使用测量出的精确时长更新总偏移量
            total_duration_offset_ms += current_line_duration_ms

        if all_audio_data:
            with open(output_audio_filepath, "wb") as file:
                file.write(all_audio_data)
            print(f"合并后的MP3文件已为幻灯片 {slide_idx + 1} 创建: {output_audio_filepath.name}")

        if all_srt_blocks:
            srt_content = "\n".join(all_srt_blocks)
            with open(output_srt_filepath, "w", encoding="utf-8") as srt_file:
                srt_file.write(srt_content)
            print(f"合并后的SRT文件已为幻灯片 {slide_idx + 1} 创建: {output_srt_filepath.name}")
        else:
            print(f"警告: 未能为幻灯片 {slide_idx + 1} 生成任何SRT块。")

        if len(manual_lines) != len(all_srt_blocks):
            warning_msg = f"幻灯片 {slide_idx + 1}: 字幕可能不完整 (共{len(manual_lines)}行, 生成{len(all_srt_blocks)}条)"
            print(warning_msg)
            if update_status_callback:
                update_status_callback(warning_msg)

        return True

    except Exception as e:
        error_msg = f"错误: TTS/SRT生成失败 (幻灯片 {slide_idx + 1}): {e}"
        print(error_msg)
        traceback.print_exc()
        if update_status_callback:
            update_status_callback(f"幻灯片 {slide_idx + 1} TTS失败: {e}")
        return False


async def run_all_slides_to_speech(
        slides_with_notes: list[tuple[int, str]],
        base_dir: Path,
        concurrency_limit: int,
        update_status_callback: callable,
        update_progress_callback: callable,
) -> tuple[int, int]:
    """
    并发处理所有幻灯片的备注，生成语音和SRT文件。
    """
    total_slides = len(slides_with_notes)
    if total_slides == 0:
        return 0, 0

    success_count = 0
    failure_count = 0

    semaphore = asyncio.Semaphore(concurrency_limit)
    tasks = []

    async def convert_with_semaphore(slide_idx: int, notes_text: str):
        nonlocal success_count, failure_count
        async with semaphore:
            if update_status_callback:
                update_status_callback(f"TTS/SRT (并发): 处理幻灯片 {slide_idx + 1}/{total_slides}...")

            if await convert_slide_to_speech_async(slide_idx, notes_text, base_dir, update_status_callback):
                success_count += 1
            else:
                failure_count += 1

            if callable(update_progress_callback):
                update_progress_callback(success_count + failure_count)

            await asyncio.sleep(0.05)

    for idx, notes in slides_with_notes:
        tasks.append(convert_with_semaphore(idx, notes))

    await asyncio.gather(*tasks)

    return success_count, failure_count


# --- 可选的测试部分 ---
async def main_test():
    """用于独立测试此模块的功能"""
    print("--- 开始独立测试 tts_worker.py (V2 - 精确时间同步) ---")

    test_slide_idx = 0
    test_base_dir = Path("./test_output")

    long_notes_text = """我们将共同探讨一个激动人心的话题，
多模态能力如何赋能教育，
开启一个超越传统文本教学的新维度。
我们将一起超越文本，拥抱多模态的教育未来。
这是我们本次分享的主要内容结构。
首先，我们会为大家描绘多模态教育的未来图景。
接着，我们将分别深入探讨四大核心的多模态生成能力：
文生文、文生图、文生音乐和文生视频，
分析它们的技术原理、主流平台、教育应用案例及价值。
最后，我们会进行总结，
并展望教师在这一变革中的关键作用。"""

    def status_update(message):
        print(f"[状态更新]: {message}")

    def progress_update(value):
        print(f"[进度更新]: {value}/1")

    success = await convert_slide_to_speech_async(
        test_slide_idx,
        long_notes_text,
        test_base_dir,
        status_update
    )

    if success:
        print("\n--- 测试成功 ---")
        print(f"请检查目录 '{test_base_dir.resolve()}' 下的 'audio' 和 'subtitles' 子目录。")
        print("播放生成的 001.mp3 并加载 001.srt 字幕，检查同步情况。")
    else:
        print("\n--- 测试失败 ---")


if __name__ == "__main__":
    asyncio.run(main_test())