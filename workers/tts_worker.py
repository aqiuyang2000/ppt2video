# workers/tts_worker_fixed.py
"""
后台工作者：处理文本转语音(TTS)和生成SRT字幕文件。
使用 MiniMax API 进行语音合成。
修复版本：正确使用API返回的字幕数据
"""
import asyncio
import io
import re
import traceback
import tempfile
import os
import json
import time
import requests
from pathlib import Path
from tts_config_manager import load_tts_config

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
        AUDIO_OUTPUT_SUBDIR = "audio_notes"
        SUBTITLES_OUTPUT_SUBDIR = "subtitles"
        
        # MiniMax API 基础配置
        MINIMAX_API_KEY = "your_api_key_here"
        MINIMAX_MODEL = "speech-2.5-hd-preview"
        
        # 语音设置 - 可通过界面选择
        MINIMAX_VOICE_ID = "male-qn-qingse"
        MINIMAX_SPEED = 1.0
        MINIMAX_VOLUME = 1.0
        MINIMAX_PITCH = 0
        MINIMAX_EMOTION = "happy"
        
        # 音频设置 - 可通过界面选择
        MINIMAX_SAMPLE_RATE = 32000  # 采样率: 16000, 24000, 32000
        MINIMAX_BITRATE = 128000     # 比特率: 64000, 128000, 192000, 256000
        MINIMAX_FORMAT = "mp3"       # 格式: mp3, wav
        MINIMAX_CHANNEL = 1          # 声道: 1(单声道), 2(立体声)
        
        # 其他设置
        MINIMAX_STREAM = False       # 是否流式输出
        MINIMAX_SUBTITLE_ENABLE = True  # 是否启用字幕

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


class MinimaxTTS:
    """MiniMax TTS API 封装类"""
    
    def __init__(self, api_key: str = None):
        # 从配置中获取API Key，如果没有则使用默认值
        default_api_key = "your_api_key_here"
        self.api_key = api_key or getattr(config, 'MINIMAX_API_KEY', default_api_key)
        self.base_url = "https://api.minimaxi.com/v1/t2a_v2"
        # 设置默认的 requests session
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        # 请求节流：限制 RPM <= 20 （约每次间隔 3.1 秒）
        self._last_req_time = 0.0
        self._min_interval_sec = 3.1
        
    def generate_audio(self, text: str, output_path: str) -> tuple[bool, dict]:
        """
        使用 MiniMax API 生成音频文件
        
        Args:
            text: 要转换的文本
            output_path: 输出音频文件路径
            
        Returns:
            tuple[bool, dict]: (是否成功生成音频, 字幕数据字典)
        """
        try:
            print("正在生成音频...")
            
            # 从配置中获取所有参数（先取全局config作为兜底）
            model = getattr(config, 'MINIMAX_MODEL', "speech-2.5-hd-preview")
            stream = getattr(config, 'MINIMAX_STREAM', False)
            subtitle_enable = getattr(config, 'MINIMAX_SUBTITLE_ENABLE', True)
            
            # 语音设置参数
            voice_id = getattr(config, 'MINIMAX_VOICE_ID', "male-qn-qingse")
            speed = getattr(config, 'MINIMAX_SPEED', 1.0)
            volume = getattr(config, 'MINIMAX_VOLUME', 1.0)
            pitch = getattr(config, 'MINIMAX_PITCH', 0)
            emotion = getattr(config, 'MINIMAX_EMOTION', "auto")
            
            # 音频设置参数
            sample_rate = getattr(config, 'MINIMAX_SAMPLE_RATE', 32000)
            bitrate = getattr(config, 'MINIMAX_BITRATE', 128000)
            audio_format = getattr(config, 'MINIMAX_FORMAT', "mp3")
            channel = getattr(config, 'MINIMAX_CHANNEL', 1)

            # 用界面保存的用户配置覆盖上述参数
            try:
                user_conf = load_tts_config()
            except Exception:
                user_conf = {}
            model = user_conf.get('model', model)
            voice_id = user_conf.get('voice_id', voice_id)
            speed = user_conf.get('speed', speed)
            volume = user_conf.get('volume', volume)
            pitch = user_conf.get('pitch', pitch)
            emotion = user_conf.get('emotion', emotion)
            sample_rate = user_conf.get('sample_rate', sample_rate)
            bitrate = user_conf.get('bitrate', bitrate)
            audio_format = user_conf.get('format', audio_format)
            channel = user_conf.get('channel', channel)

            # 约束精度：speed/volume 保留两位小数
            try:
                speed = round(float(speed), 2)
            except Exception:
                pass
            try:
                volume = round(float(volume), 2)
            except Exception:
                pass
            # pitch 整数化
            try:
                pitch = int(round(float(pitch)))
            except Exception:
                pass
            
            # 构建请求数据（emotion 为 'auto' 时不传该参数）
            voice_setting = {
                "voice_id": voice_id,
                "speed": speed,
                "vol": volume,
                "pitch": pitch
            }
            if emotion and str(emotion).lower() != "auto":
                voice_setting["emotion"] = emotion

            data = {
                "model": model,
                "text": text,
                "stream": stream,
                "voice_setting": voice_setting,
                "pronunciation_dict": {
                    "tone": []
                },
                "audio_setting": {
                    "sample_rate": sample_rate,
                    "bitrate": bitrate,
                    "format": audio_format,
                    "channel": channel
                },
                "subtitle_enable": subtitle_enable
            }
            # data_json = data.json()
            print(f"MiniMax API 请求: {data}")
            # 使用 session 发送请求
            # 速率限制：确保与上次请求间隔 >= self._min_interval_sec
            if self._last_req_time:
                now = time.time()
                wait = self._min_interval_sec - (now - self._last_req_time)
                if wait > 0:
                    time.sleep(wait)
            response = self.session.post(
                self.base_url,
                json=data,
                headers={'Authorization': f'Bearer {self.api_key}'},
                timeout=30
            )
            # 更新最近请求时间戳
            self._last_req_time = time.time()
            
            if response.status_code != 200:
                print(f"MiniMax API 错误: {response.status_code} - {response.text}")
                return False, {}
                
            parsed_json = response.json()
            print(f"MiniMax API 响应: {parsed_json}")
            
            # 检查基础响应状态
            if 'base_resp' in parsed_json:
                base_resp = parsed_json['base_resp']
                if base_resp.get('status_code', -1) != 0:
                    print(f"MiniMax API 业务错误: {base_resp.get('status_msg', 'Unknown error')}")
                    return False, {}
            
            # 检查数据部分
            if 'data' not in parsed_json:
                print(f"MiniMax API 响应缺少 data 字段: {parsed_json}")
                return False, {}
                
            data = parsed_json['data']
            
            # 检查状态
            if data.get('status') != 2:  # status=2 表示成功
                print(f"MiniMax API 音频生成状态异常: status={data.get('status')}")
                return False, {}
            
            # 检查音频数据
            if 'audio' not in data:
                print(f"MiniMax API 响应缺少 audio 字段: {data}")
                return False, {}
            
            # 获取音频数据并保存
            audio_hex = data['audio']
            if not audio_hex:
                print("MiniMax API 返回的音频数据为空或占位符")
                return False, {}
                
            try:
                audio_value = bytes.fromhex(audio_hex)
                print(f"  生成音频文件: {output_path}")
                with open(output_path, 'wb') as f:
                    f.write(audio_value)
                    
                # 获取字幕数据
                subtitle_data = {}
                if 'subtitle_file' in data and data['subtitle_file']:
                    subtitle_data = self._download_subtitle_file(data['subtitle_file'], text)
                
                # 打印额外信息（可选）
                if 'extra_info' in parsed_json:
                    extra_info = parsed_json['extra_info']
                    print(f"  音频时长: {extra_info.get('audio_length', 0)/1000:.2f}s, "
                          f"大小: {extra_info.get('audio_size', 0)} bytes")
                    
                return True, subtitle_data
            except ValueError as e:
                print(f"音频数据解码失败: {e}")
                return False, {}
            
        except requests.exceptions.RequestException as e:
            print(f"网络请求错误: {e}")
            return False, {}
        except Exception as e:
            print(f"MiniMax TTS 生成错误: {e}")
            return False, {}

    def _download_subtitle_file(self, subtitle_url: str, original_text: str) -> dict:
        """
        下载并解析MiniMax API返回的字幕文件
        
        Args:
            subtitle_url: 字幕文件URL
            original_text: 原始文本
            
        Returns:
            dict: 包含字幕数据的字典
        """
        try:
            print(f"  下载字幕文件: {subtitle_url}")
            response = self.session.get(subtitle_url, timeout=10)
            if response.status_code != 200:
                print(f"字幕文件下载失败: {response.status_code}")
                return {}
            
            # 解析字幕数据（JSON格式）
            try:
                subtitle_json = response.json()
                print(f"  字幕数据: {subtitle_json}")
                return {
                    'subtitle_data': subtitle_json,
                    'original_text': original_text,
                    'duration': subtitle_json[-1].get('time_end', 0) / 1000.0 if subtitle_json else 0
                }
            except json.JSONDecodeError:
                # 如果不是JSON，尝试解析为文本
                subtitle_text = response.text
                print(f"  字幕文本: {subtitle_text[:100]}...")
                return {
                    'subtitle_text': subtitle_text,
                    'original_text': original_text
                }
                
        except Exception as e:
            print(f"字幕文件处理错误: {e}")
            return {}


async def convert_slide_to_speech_async(
        slide_idx: int,
        notes_text: str,
        base_dir: Path,
        update_status_callback: callable
) -> bool:
    """
    为单个幻灯片将备注文本转换为语音(MP3)和SRT字幕文件。
    使用 MiniMax API 进行语音合成。
    修复版本：正确使用API返回的字幕数据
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
        # 初始化 MiniMax TTS
        tts = MinimaxTTS()
        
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

                # 使用 MiniMax API 生成音频
                success, subtitle_data = tts.generate_audio(line_text, temp_path)
                if not success:
                    print(f"警告: 第 {i + 1} 行音频生成失败，跳过")
                    if os.path.exists(temp_path):
                        os.unlink(temp_path)
                    continue

                # 检查文件是否生成成功
                if not os.path.exists(temp_path) or os.path.getsize(temp_path) == 0:
                    print(f"警告: 第 {i + 1} 行音频文件为空，跳过")
                    if os.path.exists(temp_path):
                        os.unlink(temp_path)
                    continue

                # 使用 pydub 加载音频并获取时长
                audio_segment = AudioSegment.from_mp3(temp_path)
                duration_seconds = len(audio_segment) / 1000.0

                # 添加到音频段列表
                all_audio_segments.append(audio_segment)

                # 生成 SRT 字幕块 - 优先使用API返回的字幕数据
                if subtitle_data and 'subtitle_data' in subtitle_data:
                    # 使用API返回的精确时间轴
                    print(f"  使用API返回的字幕数据")
                    api_subtitles = subtitle_data['subtitle_data']
                    
                    # API返回的是JSON数组，处理每个字幕项
                    for subtitle_item in api_subtitles:
                        srt_block_index = len(all_srt_blocks) + 1
                        # API返回的时间是毫秒，需要转换为秒，并加上累计偏移
                        start_time = current_time_offset + subtitle_item.get('time_begin', 0) / 1000.0
                        end_time = current_time_offset + subtitle_item.get('time_end', duration_seconds * 1000) / 1000.0
                        text = subtitle_item.get('text', line_text)
                        
                        srt_block = (
                            f"{srt_block_index}\n"
                            f"{format_time_srt(start_time)} --> {format_time_srt(end_time)}\n"
                            f"{text}\n"
                        )
                        all_srt_blocks.append(srt_block)
                else:
                    # 回退到手动计算时间轴
                    print(f"  使用手动计算的时间轴")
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
                current_time_offset += duration_seconds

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

            # 导出最终音频文件（先导出到临时文件，再原子替换，规避Windows权限占用问题）
            temp_out_path = output_audio_dir / f"{stem}.tmp.mp3"
            try:
                combined_audio.export(str(temp_out_path), format="mp3")
                try:
                    os.replace(str(temp_out_path), str(output_audio_filepath))
                except PermissionError:
                    # 目标文件可能被占用或只读，尝试解除只读并删除后再替换
                    try:
                        if output_audio_filepath.exists():
                            try:
                                os.chmod(str(output_audio_filepath), 0o666)
                            except Exception:
                                pass
                            os.remove(str(output_audio_filepath))
                        os.replace(str(temp_out_path), str(output_audio_filepath))
                    except Exception as e2:
                        print(f"导出MP3替换失败（权限/占用）: {e2}")
                        raise
                print(f"合并后的MP3文件已为幻灯片 {slide_idx + 1} 创建: {output_audio_filepath.name}")
            finally:
                # 清理临时文件
                try:
                    if temp_out_path.exists():
                        os.remove(str(temp_out_path))
                except Exception:
                    pass
        else:
            print(f"警告: 幻灯片 {slide_idx + 1} 没有生成任何音频段")
            return False

        # 生成 SRT 文件
        if all_srt_blocks:
            srt_content = "\n".join(all_srt_blocks)
            with open(output_srt_filepath, "w", encoding="utf-8") as srt_file:
                srt_file.write(srt_content)
            print(f"合并后的SRT文件已为幻灯片 {slide_idx + 1} 创建: {output_srt_filepath.name}")
        else:
            print(f"警告: 幻灯片 {slide_idx + 1} 没有生成任何字幕块")

        if update_status_callback:
            update_status_callback(f"幻灯片 {slide_idx + 1} 处理完成")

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

    # 由于 MiniMax API 可能有速率限制，建议降低并发数
    semaphore = asyncio.Semaphore(min(concurrency_limit, 3))
    tasks = []

    async def convert_with_semaphore(slide_idx: int, notes_text: str):
        nonlocal success_count, failure_count
        async with semaphore:
            if update_status_callback:
                update_status_callback(f"TTS/SRT (MiniMax): 处理幻灯片 {slide_idx + 1}/{total_slides}...")

            if await convert_slide_to_speech_async(slide_idx, notes_text, base_dir, update_status_callback):
                success_count += 1
            else:
                failure_count += 1

            if callable(update_progress_callback):
                update_progress_callback(success_count + failure_count)

            # 添加延迟以避免 API 速率限制
            await asyncio.sleep(0.5)

    for idx, notes in slides_with_notes:
        tasks.append(convert_with_semaphore(idx, notes))

    await asyncio.gather(*tasks)

    return success_count, failure_count


# --- 可选的测试部分 ---
async def main_test():
    """用于独立测试此模块的功能"""
    print("--- 开始独立测试 tts_worker_fixed.py (MiniMax API 修复版本) ---")

    test_slide_idx = 0
    test_base_dir = Path("./test_output")

    # 测试单行文本
    simple_text = "今天是不是很开心呀，当然了！"
    
    # 测试多行文本
    long_notes_text = """我们将共同探讨一个激动人心的话题，
多模态能力如何赋能教育，
开启一个超越传统文本教学的新维度。
我们将一起超越文本，拥抱多模态的教育未来。"""

    def status_update(message):
        print(f"[状态更新]: {message}")

    def progress_update(value):
        print(f"[进度更新]: {value}/1")

    print("=== 测试单行文本 ===")
    success1 = await convert_slide_to_speech_async(
        0,
        simple_text,
        test_base_dir,
        status_update
    )

    print("\n=== 测试多行文本 ===")
    success2 = await convert_slide_to_speech_async(
        1,
        long_notes_text,
        test_base_dir,
        status_update
    )

    if success1 and success2:
        print("\n--- 测试成功 ---")
        print(f"请检查目录 '{test_base_dir.resolve()}' 下的 'audio_notes' 和 'subtitles' 子目录。")
        print("播放生成的 MP3 文件并加载对应的 SRT 字幕，检查同步情况。")
    else:
        print("\n--- 测试失败 ---")
        print(f"单行测试: {'成功' if success1 else '失败'}")
        print(f"多行测试: {'成功' if success2 else '失败'}")


if __name__ == "__main__":
    asyncio.run(main_test())