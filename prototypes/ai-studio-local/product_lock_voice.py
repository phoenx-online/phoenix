"""V0.7 product-lock audio-only bridge for V0.6's verified two-second synthetic clip.
No visual re-encode, no long narration truncation, publication always HOLD.
"""
from __future__ import annotations
import argparse, json, shutil, subprocess
from pathlib import Path
from product_lock import verify, names, FORMATS, FRAMES, FPS, SECONDS, file_info, local_input, ff, sha, json_bytes, require, JOBS
from filipino_voice import audio_metrics
from verify_preview import bounded_file


def video_hash(path):
    # Hash only decoded video pixels, in frame order. Audio remux cannot affect it.
    raw=ff([*local_input(path),'-map','0:v:0','-an','-pix_fmt','yuv420p','-f','hash','-hash','sha256','-'])
    return raw.decode().strip()


def remux(bundle,audio,output,ratio,reviewed_preview_sha,provider):
    require(ratio in FORMATS and provider in ('voxcpm2','qnvoice','local_qa_tone'),'Unsupported ratio/provider')
    require(not output.resolve().is_relative_to(bundle.resolve()) and not bundle.resolve().is_relative_to(output.resolve()),'Separate output required')
    verified=verify(bundle)
    row=next(x for x in verified['variants'] if x['ratio']==ratio)
    source=bundle/names(ratio)[2]
    require(row['preview']['sha256']==reviewed_preview_sha,'Exact reviewed preview SHA required')
    metrics=audio_metrics(audio)
    require(metrics['duration_ms']<=SECONDS*1000,'Narration longer than visual; do not truncate or accelerate')
    before=video_hash(source); orig=file_info(source)['sha256']
    output.mkdir(mode=0o700,parents=False,exist_ok=False)
    try:
        target=output/'preview.mp4'
        ff(['-n',*local_input(source),*local_input(audio),'-map','0:v:0','-map','1:a:0','-c:v','copy',
            '-af',f'apad,atrim=duration={SECONDS},aresample=48000','-c:a','aac','-ac','1','-t',SECONDS,'-movflags','+faststart',target])
        require(video_hash(target)==before,'Decoded video changed')
        info=json.loads(subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-count_frames',
            '-show_entries','stream=codec_type,codec_name,width,height,r_frame_rate,nb_read_frames:format=duration','-of','json',str(target.resolve())],timeout=20))
        w,h=FORMATS[ratio];v,a=info['streams']
        require(v=={'codec_name':'h264','codec_type':'video','width':w,'height':h,'r_frame_rate':f'{FPS}/1','nb_read_frames':str(FRAMES)} and a['codec_type']=='audio' and a['codec_name']=='aac','Unexpected output streams')
        require(abs(float(info['format']['duration'])-SECONDS)<.07,'Unexpected output duration')
        require(file_info(source)['sha256']==orig and audio_metrics(audio)['sha256']==metrics['sha256'],'Source changed')
        report={'schema':'pcie.locked_voice_preview.v1','mode':'SYNTHETIC_DEV','source_preview_sha256':orig,
            'source_audio_sha256':metrics['sha256'],'declared_provider':provider,'output':file_info(target),'decoded_video_hash':before,
            'visual_frames_unchanged':True,'frame_count':FRAMES,'approval':'HOLD','publication_enabled':False,
            'speech_quality':'NOT_REVIEWED','warning':'Diagnostic tone is not narration' if provider=='local_qa_tone' else 'Native listener review required'}
        (output/'manifest.json').write_bytes(json_bytes(report));return report
    except BaseException:
        shutil.rmtree(output);raise


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,required=True);p.add_argument('--audio',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--ratio',choices=FORMATS,default='9:16')
    p.add_argument('--provider',choices=('voxcpm2','qnvoice','local_qa_tone'),required=True);p.add_argument('--reviewed-preview-sha256',required=True);a=p.parse_args()
    try:print(json_bytes(remux(a.bundle,a.audio,a.output,a.ratio,a.reviewed_preview_sha256,a.provider)).decode(),end='')
    finally:JOBS.close()

if __name__=='__main__':main()
