import sys, subprocess
out, files = sys.argv[1], sys.argv[2:]
args, fc = [], ""
for i, f in enumerate(files):
    args += ["-i", f]
    fc += f"[{i}:v]setsar=1,fps=60,setpts=PTS-STARTPTS[v{i}];[{i}:a]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}];"
fc += "".join(f"[v{i}][a{i}]" for i in range(len(files))) + f"concat=n={len(files)}:v=1:a=1[v][a]"
subprocess.run(["ffmpeg","-nostdin","-v","error","-y",*args,"-filter_complex",fc,"-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","20","-profile:v","high","-r","60","-g","120","-c:a","aac","-b:a","192k","-movflags","+faststart",out],check=True)
print(subprocess.check_output(["ffprobe","-v","error","-show_entries","stream=codec_type,duration","-of","compact",out]).decode())
