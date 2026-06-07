# 页面效果在image文件夹下
bilibili演示视频：
【AI 英语口语陪练】 https://www.bilibili.com/video/BV12KEh65EeF/?share_source=copy_web&vd_source=a5bc7cfb2828cf809660b22faac4bb8d

# AI 英语口语陪练
开发一款英语口语练习工具，帮助用户在指定场景下进行真实对话训练。
支持场景选择（面试 / 点餐 / 会议等）、实时语音对话、发音评测、语法/表达纠错与课后总结等。需综合考虑对话交互的自然度，语音端到端流畅性和延迟性，纠错的精准度与时机，口语能力提升的可量化反馈等。

# 前端启动
cd frontend_app
npm install
npm run dev

# 后端启动
conda create -n ai_spoken_env python=3.10 -y
conda activate ai_spoken_env
cd backend_app
pip install -r requirements.txt                                                                
uvicorn main:app --reload --port 8000
mysql和redis测试健康接口：                                                                                            
curl http://127.0.0.1:8000/api/health
