# sentiment_analyzer.py
import asyncio
import aiohttp
from textblob import TextBlob
import pandas as pd
import numpy as np
from typing import Dict, List

class CryptoSentimentAnalyzer:
    """Real-time sentiment från sociala medier och nyheter"""
    
    def __init__(self):
        self.sources = {
            'twitter': 'https://api.twitter.com/2/',
            'reddit': 'https://api.reddit.com/',
            'news': 'https://newsapi.org/v2/'
        }
        
        self.sentiment_buffer = []
        self.fear_greed_index = 50  # Neutral start
        
    async def get_twitter_sentiment(self, query: str = "bitcoin") -> float:
        """Hämta Twitter sentiment"""
        
        # Skulle behöva Twitter API keys
        tweets = await self._fetch_tweets(query, limit=100)
        
        sentiments = []
        for tweet in tweets:
            blob = TextBlob(tweet['text'])
            sentiments.append(blob.sentiment.polarity)
        
        return np.mean(sentiments) if sentiments else 0
    
    async def get_reddit_sentiment(self, subreddit: str = "cryptocurrency") -> float:
        """Analysera Reddit sentiment"""
        
        posts = await self._fetch_reddit_posts(subreddit, limit=50)
        
        sentiments = []
        for post in posts:
            text = f"{post['title']} {post.get('selftext', '')}"
            blob = TextBlob(text)
            
            # Vikta baserat på upvotes
            weight = np.log1p(post.get('score', 1))
            sentiments.append(blob.sentiment.polarity * weight)
        
        return np.mean(sentiments) if sentiments else 0
    
    async def calculate_fear_greed_index(self) -> float:
        """Beräkna anpassad Fear & Greed Index"""
        
        components = {}
        
        # 1. Volatility (25%)
        components['volatility'] = await self._get_volatility_score()
        
        # 2. Market Momentum (25%)
        components['momentum'] = await self._get_momentum_score()
        
        # 3. Social Media Sentiment (15%)
        components['social'] = await self._get_social_sentiment_score()
        
        # 4. Dominance (10%)
        components['dominance'] = await self._get_btc_dominance_score()
        
        # 5. Volume (25%)
        components['volume'] = await self._get_volume_score()
        
        # Weighted average
        weights = {
            'volatility': 0.25,
            'momentum': 0.25,
            'social': 0.15,
            'dominance': 0.10,
            'volume': 0.25
        }
        
        fear_greed = sum(
            components[k] * weights[k] 
            for k in components
        )
        
        self.fear_greed_index = fear_greed
        
        return fear_greed
    
    def get_sentiment_signal(self) -> str:
        """Konvertera sentiment till trading signal"""
        
        if self.fear_greed_index < 20:
            return "extreme_fear"  # Potential köp
        elif self.fear_greed_index < 40:
            return "fear"
        elif self.fear_greed_index < 60:
            return "neutral"
        elif self.fear_greed_index < 80:
            return "greed"
        else:
            return "extreme_greed"  # Potential sälj
    
    async def _fetch_tweets(self, query: str, limit: int) -> List[Dict]:
        """Fetch tweets (placeholder - needs API key)"""
        # Placeholder implementation
        return [{'text': f'Sample tweet about {query}', 'score': 100} for _ in range(limit)]
    
    async def _fetch_reddit_posts(self, subreddit: str, limit: int) -> List[Dict]:
        """Fetch Reddit posts (placeholder - needs API setup)"""
        # Placeholder implementation
        return [{'title': f'Post from r/{subreddit}', 'selftext': 'Content', 'score': 100} for _ in range(limit)]
    
    async def _get_volatility_score(self) -> float:
        """Calculate volatility score (0-100)"""
        # Placeholder - would calculate from actual volatility data
        return 50
    
    async def _get_momentum_score(self) -> float:
        """Calculate momentum score (0-100)"""
        # Placeholder - would calculate from price momentum
        return 50
    
    async def _get_social_sentiment_score(self) -> float:
        """Calculate social sentiment score (0-100)"""
        # Placeholder - would aggregate from social media
        return 50
    
    async def _get_btc_dominance_score(self) -> float:
        """Calculate BTC dominance score (0-100)"""
        # Placeholder - would fetch from market data
        return 50
    
    async def _get_volume_score(self) -> float:
        """Calculate volume score (0-100)"""
        # Placeholder - would calculate from volume data
        return 50