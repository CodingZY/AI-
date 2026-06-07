1. 用户在前端选择场景，点击开始练习时，前端跳转到联系界面，后端拿到前端传回的场景和对话目标字段，创建session_id
2. 用户在前端点击麦克风按住说话，前端发送音频 bytes，后端暂存到ASRService
4. 前端发送 stop_speaking：
- ASR得到用户文本，保存用户消息到 Redis，异步调用LLM对用户文本生成纠错，保存并返回 correction得到当前句子的语法和互动得分，讯飞语音测评API进行语音测评得到当前句子的发音和流利度得分
- 调 LLM 流式生成回复(prompt加入之前前端传回的对话目标)，返回 llm_text_chunk
- 调用 TTS，把音频 bytes 发回前