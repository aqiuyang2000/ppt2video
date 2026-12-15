# workers/video_worker.py
"""
后台工作者：使用 FFmpeg 处理所有视频合成和合并任务。
"""
import os
import shutil
import subprocess
import traceback
from pathlib import Path
import concurrent.futures
import re
# 项目内部模块
import config

def _create_single_slide_video_task(
    slide_num: int,
    pptx_dir: Path,
    subtitle_config: dict,
    update_status_callback: callable
) -> str:
    """
    【此函数在后台线程池中执行】
    使用 FFmpeg 为单个幻灯片合成视频。
    
    Args:
        slide_num (int): 幻灯片编号 (从1开始)。
        pptx_dir (Path): PPTX文件所在目录。
        subtitle_config (dict): 字幕相关配置。
        update_status_callback (callable): 更新状态回调。

    Returns:
        str: 任务结果状态码 ('success', 'skipped_png', 'skipped_mp3', 'ffmpeg_error', etc.)
    """
    audio_dir = pptx_dir / config.AUDIO_OUTPUT_SUBDIR
    png_dir = pptx_dir / config.IMAGE_OUTPUT_SUBDIR
    video_out_dir = pptx_dir / config.VIDEO_OUTPUT_SUBDIR
    subtitles_out_dir = pptx_dir / config.SUBTITLES_OUTPUT_SUBDIR
    video_out_dir.mkdir(parents=True, exist_ok=True)

    stem = f"{slide_num:03d}"
    png_file = png_dir / f"{stem}.png"
    mp3_file = audio_dir / f"{stem}.mp3"
    srt_file = subtitles_out_dir / f"{stem}.srt"
    out_mp4_file = video_out_dir / f"{stem}.mp4"
    temp_base_video_file = video_out_dir / f"{stem}_base_temp.mp4"
    temp_wav_file = audio_dir / f"{stem}_temp_for_sync.wav"

    # 检查输入文件是否存在
    if not png_file.exists():
        print(f"⚠ 幻灯片 {slide_num}: 缺少图片文件 {png_file.name}，跳过视频合成。")
        return "skipped_png"
    if not mp3_file.exists():
        print(f"⚠ 幻灯片 {slide_num}: 缺少音频文件 {mp3_file.name}，跳过视频合成。")
        return "skipped_mp3"

    try:
        # --- 步骤 1: (可选但推荐) MP3 -> WAV，解决音画同步问题 ---
        audio_input_for_video = mp3_file
        try:
            if temp_wav_file.exists(): temp_wav_file.unlink()
            convert_to_wav_cmd = [
                "ffmpeg", "-y", "-i", str(mp3_file), "-vn", "-acodec", "pcm_s16le", 
                "-ar", "44100", "-ac", "2", str(temp_wav_file)
            ]
            subprocess.run(convert_to_wav_cmd, check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
            audio_input_for_video = temp_wav_file
            print(f"ℹ 幻灯片 {slide_num}: MP3已成功转换为WAV用于同步。")
        except Exception:
            print(f"警告: MP3转WAV失败 (幻灯片 {slide_num})，将使用原始MP3，可能存在微小音画延迟。")

        # --- 步骤 2: 合成无字幕的基础视频 ---
        w_res, h_res = config.FFMPEG_TARGET_RES
        ffmpeg_base_cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", str(png_file),
            "-i", str(audio_input_for_video),
            "-vf", f"scale={w_res}:{h_res}:force_original_aspect_ratio=decrease,pad={w_res}:{h_res}:(ow-iw)/2:(oh-ih)/2,setsar=1",
            "-c:v", "libx264", "-preset", config.FFMPEG_VIDEO_PRESET, "-crf", str(config.FFMPEG_CRF),
            "-tune", "stillimage", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", config.FFMPEG_AUDIO_BITRATE,
            "-shortest", str(temp_base_video_file)
        ]
        subprocess.run(ffmpeg_base_cmd, check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')

        # --- 步骤 3: 如果需要，烧录SRT字幕 ---
        subtitles_added = False
        if subtitle_config.get("enabled") and srt_file.exists():
            print(f"ℹ 幻灯片 {slide_num}: 尝试使用FFmpeg烧录SRT字幕...")
            
            # 构建ASS样式的字幕滤镜参数
            primary_color_bgr = subtitle_config['color'][5:7] + subtitle_config['color'][3:5] + subtitle_config['color'][1:3]
            stroke_color_bgr = config.DEFAULT_SUBTITLE_STROKE_COLOR[5:7] + config.DEFAULT_SUBTITLE_STROKE_COLOR[3:5] + config.DEFAULT_SUBTITLE_STROKE_COLOR[1:3]
            margin_v = int(h_res * config.DEFAULT_SUBTITLE_MARGIN_BOTTOM_PERCENT)

            style_args = [
                f"FontName={Path(subtitle_config['font_path']).stem if subtitle_config.get('font_path') else 'SimHei'}",
                f"FontSize={config.FFMPEG_SUBTITLE_FONT_SIZE_PT}",
                f"PrimaryColour=&H00{primary_color_bgr}",
                "BorderStyle=3", # 描边效果
                f"BackColour=&H00{stroke_color_bgr}",
                f"Outline={config.DEFAULT_SUBTITLE_STROKE_WIDTH}",
                "Shadow=0",
                "Alignment=2", # 底部居中
                f"MarginV={margin_v}",
            ]
            
            # FFmpeg需要转义Windows路径中的冒号
            srt_path_escaped = str(srt_file.resolve()).replace('\\', '/').replace(':', '\\:')
            
            ffmpeg_subs_cmd = [
                "ffmpeg", "-y", "-i", str(temp_base_video_file),
                "-vf", f"subtitles='{srt_path_escaped}':force_style='{','.join(style_args)}'",
                "-c:a", "copy", str(out_mp4_file)
            ]
            try:
                subprocess.run(ffmpeg_subs_cmd, check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
                subtitles_added = True
            except subprocess.CalledProcessError as e:
                err_msg = e.stderr.strip() if e.stderr else "未知FFmpeg错误 (SRT burn-in)"
                print(f"FFmpeg SRT字幕烧录失败 (幻灯片 {slide_num}):\n{err_msg}");
        
        # --- 步骤 4: 文件收尾 ---
        if subtitles_added:
            # 带字幕的视频已经生成在 out_mp4_file
            print(f"✅ 幻灯片 {slide_num}: 带字幕视频生成成功。")
        else:
            # 将无字幕的基础视频重命名为最终文件
            if out_mp4_file.exists(): out_mp4_file.unlink()
            shutil.move(str(temp_base_video_file), str(out_mp4_file))
            print(f"✅ 幻灯片 {slide_num}: 无字幕视频生成成功。")
        
        return "success"
        
    except subprocess.CalledProcessError as e:
        err_msg = e.stderr.strip() if e.stderr else f"未知FFmpeg错误"
        print(f"FFmpeg视频合成失败 (幻灯片 {slide_num}):\n{err_msg}");
        return "ffmpeg_error"
    except FileNotFoundError:
        print("FFmpeg未找到。请确保已正确安装并配置路径。")
        return "ffmpeg_not_found"
    except Exception as e:
        print(f"视频合成线程出现未知异常 (幻灯片 {slide_num}): {e}")
        traceback.print_exc()
        return "unknown_error"
    finally:
        # 清理临时文件
        if temp_base_video_file.exists(): temp_base_video_file.unlink(missing_ok=True)
        if temp_wav_file.exists(): temp_wav_file.unlink(missing_ok=True)


def run_create_all_videos(
    slides_info: list[int],
    pptx_path: str,
    concurrency: int,
    subtitle_config: dict,
    update_status_callback: callable,
    update_progress_callback: callable,
) -> bool:
    """
    【此函数在后台线程中启动】
    并发为所有幻灯片创建视频。
    """
    pptx_dir = Path(pptx_path).parent
    total_tasks = len(slides_info)
    if total_tasks == 0:
        return True

    if update_progress_callback:
        update_progress_callback(0, total_tasks)

    created_count, error_count, skipped_count = 0, 0, 0
    ffmpeg_found = True

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
        future_to_slide_num = {
            executor.submit(
                _create_single_slide_video_task, slide_num, pptx_dir, subtitle_config, update_status_callback
            ): slide_num for slide_num in slides_info
        }

        for i, future in enumerate(concurrent.futures.as_completed(future_to_slide_num)):
            slide_num = future_to_slide_num[future]
            update_status_callback(f"视频合成 (并发): {i + 1}/{total_tasks} (幻灯片 {slide_num})")
            
            try:
                result = future.result()
                if result == "success":
                    created_count += 1
                elif result.startswith("skipped"):
                    skipped_count += 1
                elif result == "ffmpeg_not_found":
                    ffmpeg_found = False
                    error_count = total_tasks # 如果ffmpeg找不到，所有任务都算失败
                    break
                else:
                    error_count += 1
            except Exception as exc:
                print(f"视频合成线程池任务异常 (幻灯片 {slide_num}): {exc}")
                traceback.print_exc()
                error_count += 1
            
            if update_progress_callback:
                update_progress_callback(i + 1)
    
    if not ffmpeg_found:
        update_status_callback("FFmpeg未找到，视频合成中止。")
        return False

    final_message = f"视频合成: {created_count}成功, {error_count}失败, {skipped_count}跳过。"
    update_status_callback(final_message)

    # 只要没有错误，就认为整体成功（跳过是预期行为）
    return error_count == 0


def run_combine_all_videos(pptx_path_str: str, update_status_callback: callable) -> tuple[bool, str]:
    """
    【此函数在后台线程中启动】
    合并所有单个生成的视频。
    """
    pptx_path = Path(pptx_path_str)
    pptx_dir = pptx_path.parent
    video_input_dir = pptx_dir / config.VIDEO_OUTPUT_SUBDIR
    output_filename = f"{pptx_path.stem}_combined_video.mp4"
    output_combined_video_path = pptx_dir / output_filename
    list_file_path = video_input_dir / config.FFMPEG_CONCAT_LIST_FILENAME

    if not video_input_dir.is_dir():
        return False, f"视频目录 '{config.VIDEO_OUTPUT_SUBDIR}' 不存在。"

    # 查找所有非临时的mp4文件并排序
    mp4_files = sorted(
        [f for f in video_input_dir.glob("*.mp4")
         if not f.name.endswith("_base_temp.mp4") and f.name != output_filename],
        key=lambda p: int(re.search(r'(\d+)', p.stem).group(1)) if re.search(r'(\d+)', p.stem) else 0
    )

    if not mp4_files:
        return True, "没有找到可合并的视频文件。"
    
    if len(mp4_files) == 1:
        # 只有一个视频，直接重命名
        source_file = mp4_files[0]
        if source_file.resolve() != output_combined_video_path.resolve():
            shutil.move(str(source_file), str(output_combined_video_path))
        msg = f"单个视频已处理为 '{output_filename}'。"
        update_status_callback(msg)
        return True, str(output_combined_video_path)

    update_status_callback(f"准备合并 {len(mp4_files)} 个视频...")

    try:
        # 创建ffmpeg需要的列表文件
        with open(list_file_path, "w", encoding="utf-8") as f:
            for video_file in mp4_files:
                f.write(f"file '{video_file.resolve().as_posix()}'\n")

        update_status_callback("正在使用FFmpeg进行合并...")
        
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file_path),
            "-c", "copy", str(output_combined_video_path)
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
        
        msg = f"视频已成功合并为: '{output_filename}'"
        update_status_callback(msg)
        return True, str(output_combined_video_path)

    except Exception as e:
        err_msg = str(e)
        if isinstance(e, subprocess.CalledProcessError):
            err_msg = e.stderr.strip() if e.stderr else "未知FFmpeg错误"
        full_err = f"FFmpeg合并失败: {err_msg}"
        print(full_err)
        traceback.print_exc()
        update_status_callback("视频合并失败。")
        return False, ""
    finally:
        if list_file_path.exists():
            list_file_path.unlink(missing_ok=True)