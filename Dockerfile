FROM python:3.9 

ADD npc_token_bot.py .
ADD .env .
ADD firefox_JApYJfHNUR.png .

RUN pip install discord python-dotenv

CMD ["python", "./npc_token_bot.py"] 
