1. 对话进行中：用户和 AI 的每轮对话写入redis。
2. LLM 陪练回复时从 Redis 当前会话里取最近 20 条内容作为上下文进行回复。
3. 课后总结：用户结束练习 HTTP 调用 `POST /api/sessions/{session_id}/summary`，从 Redis 中取出当前会话的所有内容和corrections，调用LLM进行总结：
```json
{
  "scores": {
    "pronunciation": 0,
    "fluency": 0,
    "grammar": 0,
    "vocabulary": 0,
    "interaction": 0,
    "overall": 0
  },
  "summary_text": "本次练习的整体评价",
  "strengths": ["表现好的地方"],
  "improvements": ["需要改进的地方"],
  "practice_plan": ["后续练习建议"],
  "correction_overview": {
    "total_count": 0,
    "main_error_types": ["grammar", "pronunciation", "vocabulary"]
  },
  "dialogue_overview": {
    "scenario": "interview",
    "turn_count": 0,
    "compressed_content": "Redis 对话历史压缩后的摘要"
  }
}
```

- /D:/yanjiusheng/gongzuo/AI Spoken English Practice Partner/backend_app/models/memory_manager.py         
      - Redis 存当前会话消息：practice:history:{session_id}                                                 
      - Redis 存当前会话纠错：practice:corrections:{session_id}                                             
      - compress_and_save() 现在只保存 summary，并清理 Redis 两个 key                                       
- /D:/yanjiusheng/gongzuo/AI Spoken English Practice Partner/backend_app/services/llm_service.py
    - generate_summary() 现在接收 messages + corrections                                                  
    - summary 里包含 dialogue_overview.compressed_content                                                 
    - 不再单独生成 practice_messages.content                                                              
- /D:/yanjiusheng/gongzuo/AI Spoken English Practice Partner/backend_app/api/routes.py                    
    - POST /api/sessions/{session_id}/summary 会从 Redis 取：                                             
        - 当前会话全部消息                                                                                
        - 当前会话全部 corrections                                                                        
    - 然后调用 LLM 生成 summary 并写入 practice_summaries                                                 
- /D:/yanjiusheng/gongzuo/AI Spoken English Practice Partner/backend_app/api/ws_chat.py                   
    - 每次纠错结果会同时写入 Redis corrections 和 MySQL corrections