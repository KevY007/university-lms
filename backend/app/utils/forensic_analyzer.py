"""
Forensic Analysis Module for Handwriting
Handles OCR extraction, plagiarism detection, and writer verification
"""

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
import json
import os
import cv2

from app.core import llm as llm_layer
from app.utils.ensemble_verifier import EnsembleWriterVerifier


class ForensicAnalyzer:
    """
    Unified forensic analysis: OCR + Plagiarism + Writer Verification
    """
    
    def __init__(self, use_ensemble: bool = True):
        # Plagiarism Detection
        self.tfidf_vectorizer = TfidfVectorizer(
            ngram_range=(1, 3),  # Unigrams + bigrams + trigrams
            max_features=5000,
            stop_words='english',
            lowercase=True
        )
        
        # LLM for semantic plagiarism (through the provider-agnostic app.core.llm layer)
        self.llm = llm_layer.llm_available("fast")
        if not self.llm:
            print("Warning: no LLM API key configured. Semantic plagiarism detection will be unavailable.")
        
        # Adaptive writer verifier (enhanced preprocessing + classical features +
        # per-student adaptive thresholds). use_mobilenet=False on purpose: the
        # ensemble's MobileNet branch calls WriterVerifier.verify_writer(), which
        # the shipped WriterVerifier does not implement, and its adaptive
        # thresholds are derived from the *classical* baseline statistics — so a
        # blended classical+MobileNet score would be compared against a
        # classical-scale threshold. Classical-only keeps the decision consistent
        # and matches the run_forensic_analysis path exactly.
        self.use_ensemble = use_ensemble
        if use_ensemble:
            try:
                self.ensemble_verifier = EnsembleWriterVerifier(
                    use_mobilenet=False,
                    mobilenet_model_path=None
                )
                print("✅ Adaptive writer verifier initialized (classical features + adaptive thresholds)")
            except Exception as e:
                print(f"⚠️ Ensemble verifier failed to initialize: {e}")
                self.use_ensemble = False
                self.ensemble_verifier = None
        else:
            self.ensemble_verifier = None
    
    async def extract_text_simple(self, image_path: Path) -> Dict:
        """
        Simple OCR using pytesseract (fallback/basic implementation)
        For production, this can be replaced with TrOCR model
        """
        try:
            import pytesseract
            from PIL import Image
            
            # Load preprocessed image
            image = Image.open(image_path)
            
            # Extract text
            text = pytesseract.image_to_string(image)
            
            # Get confidence data (if available)
            try:
                data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
                confidences = [int(conf) for conf in data['conf'] if conf != '-1']
                avg_confidence = np.mean(confidences) / 100 if confidences else 0.0
            except:
                avg_confidence = 0.8  # Default confidence
            
            return {
                "text": text.strip(),
                "confidence": float(avg_confidence),
                "word_count": len(text.split()),
                "char_count": len(text),
                "method": "pytesseract"
            }
        except ImportError:
            # pytesseract (and the Tesseract binary) are optional: Tesseract is weak on handwriting and
            # every caller already falls back to Gemini vision when this returns no text, so treat a
            # missing package exactly like a missing binary instead of failing the whole analysis.
            return {
                "text": "",
                "confidence": 0.0,
                "word_count": 0,
                "char_count": 0,
                "error": "pytesseract not installed (optional); the Gemini vision OCR is used instead",
                "method": "pytesseract"
            }
        except Exception as e:
            return {
                "text": "",
                "confidence": 0.0,
                "word_count": 0,
                "char_count": 0,
                "error": str(e),
                "method": "pytesseract"
            }
    
    async def check_plagiarism_tfidf(
        self,
        submission_text: str,
        all_submissions: List[Dict]
    ) -> Dict:
        """
        TF-IDF based mathematical similarity detection
        
        Args:
            submission_text: Text to check
            all_submissions: List of dicts with 'id', 'student_id', 'ocr_text'
        
        Returns:
            Dict with similarity scores and matches
        """
        if len(all_submissions) < 1:
            return {
                "similarity_score": 0.0,
                "matches": [],
                "flagged": False,
                "method": "tfidf_cosine"
            }
        
        # Filter out empty texts
        valid_submissions = [
            sub for sub in all_submissions
            if sub.get('ocr_text') and sub['ocr_text'].strip()
        ]
        
        if len(valid_submissions) < 1:
            return {
                "similarity_score": 0.0,
                "matches": [],
                "flagged": False,
                "method": "tfidf_cosine"
            }
        
        try:
            # Build corpus
            corpus = [sub['ocr_text'] for sub in valid_submissions]
            corpus.append(submission_text)
            
            # TF-IDF Vectorization
            tfidf_matrix = self.tfidf_vectorizer.fit_transform(corpus)
            
            # Cosine Similarity (current submission vs all others)
            current_vec = tfidf_matrix[-1]
            similarities = cosine_similarity(current_vec, tfidf_matrix[:-1]).flatten()
            
            # Find top matches
            top_indices = similarities.argsort()[-5:][::-1]  # Top 5 matches
            matches = []
            
            for idx in top_indices:
                if similarities[idx] > 0.30:  # 30% threshold for reporting
                    matches.append({
                        "submission_id": valid_submissions[idx]['id'],
                        "student_id": valid_submissions[idx]['student_id'],
                        "similarity": float(similarities[idx]),
                        "similarity_percent": round(float(similarities[idx]) * 100, 2),
                        "matched_text_sample": valid_submissions[idx]['ocr_text'][:200]
                    })
            
            max_similarity = float(similarities.max()) if len(similarities) > 0 else 0.0
            flagged = max_similarity > 0.70  # 70% threshold for flagging
            
            return {
                "similarity_score": round(max_similarity * 100, 2),
                "matches": matches,
                "flagged": flagged,
                "method": "tfidf_cosine"
            }
        except Exception as e:
            return {
                "similarity_score": 0.0,
                "matches": [],
                "flagged": False,
                "error": str(e),
                "method": "tfidf_cosine"
            }
    
    async def check_plagiarism_llm(
        self,
        submission_text: str,
        matched_texts: List[str]
    ) -> Dict:
        """
        Groq LLM semantic paraphrasing detection
        
        Args:
            submission_text: Current submission text
            matched_texts: Texts with high TF-IDF similarity
        
        Returns:
            Dict with semantic analysis results
        """
        if not self.llm:
            return {
                "semantic_match": False,
                "confidence": 0.0,
                "explanation": "LLM not configured (no AI provider key)",
                "method": "llm_semantic"
            }
        
        if not matched_texts:
            return {
                "semantic_match": False,
                "confidence": 0.0,
                "explanation": "No texts to compare",
                "method": "llm_semantic"
            }
        
        try:
            # Limit texts to analyze (avoid token limits)
            texts_to_check = matched_texts[:3]
            
            prompt = f"""Analyze if the following texts show signs of plagiarism through paraphrasing or similar content.

SUBMISSION TO CHECK:
{submission_text[:1000]}

REFERENCE TEXTS TO COMPARE AGAINST:
{' | '.join([t[:500] for t in texts_to_check])}

Respond ONLY with valid JSON in this exact format:
{{
  "is_paraphrased": true or false,
  "confidence": 0.0 to 1.0,
  "explanation": "brief explanation"
}}"""

            import asyncio

            try:
                result = await asyncio.to_thread(
                    llm_layer.complete_json,
                    "fast",
                    [{"role": "user", "content": prompt}],
                    max_tokens=400,
                    temperature=0,
                    json_mode=True,
                )
            except llm_layer.LLMError as exc:
                return {
                    "semantic_match": False,
                    "confidence": 0.0,
                    "explanation": f"Failed to get an LLM response: {exc}",
                    "method": "llm_semantic"
                }
            return {
                "semantic_match": result.get('is_paraphrased', False),
                "confidence": float(result.get('confidence', 0.0)),
                "explanation": result.get('explanation', ''),
                "method": "llm_semantic"
            }
        except Exception as e:
            return {
                "semantic_match": False,
                "confidence": 0.0,
                "explanation": f"Error in semantic analysis: {str(e)}",
                "method": "llm_semantic"
            }
    
    def verify_writer(
        self,
        submission_image_path: Path,
        baseline_image_paths: List[Path]
    ) -> Dict:
        """
        Writer verification using Ensemble approach (Enhanced Preprocessing + Classical + MobileNetV3)
        
        Args:
            submission_image_path: Path to submission image
            baseline_image_paths: Paths to student's baseline samples
        
        Returns:
            Dict with verification results
        """
        if not baseline_image_paths:
            return {
                "verified": False,
                "confidence": 0.0,
                "similarity_score": 0.0,
                "baseline_count": 0,
                "flagged": True,
                "decision": "ERROR",
                "message": "Student has not enrolled handwriting samples"
            }
        
        # Use ensemble verifier if available
        if self.use_ensemble and self.ensemble_verifier is not None:
            try:
                result = self.ensemble_verifier.verify(
                    baseline_image_paths,
                    submission_image_path
                )
                
                # Convert ensemble result to standard format
                if result.get('decision') == 'ERROR':
                    return {
                        "verified": False,
                        "confidence": 0.0,
                        "similarity_score": 0.0,
                        "baseline_count": len(baseline_image_paths),
                        "flagged": True,
                        "decision": "ERROR",
                        "error": result.get('error', 'Unknown error'),
                        "method": "ensemble"
                    }
                
                # Map decision to old format
                verified = result['decision'] == 'VERIFIED'
                flagged = result['decision'] in ['FLAGGED', 'UNCERTAIN']
                
                return {
                    "verified": verified,
                    "confidence": result['confidence'],
                    "similarity_score": result['score'],
                    "baseline_count": result['baseline_stats']['valid_count'],
                    "flagged": flagged,
                    "decision": result['decision'],
                    "method": result['method'],
                    "classical_score": result.get('classical_score'),
                    "mobilenet_score": result.get('mobilenet_score'),
                    "thresholds": result.get('thresholds'),
                    "feature_details": result.get('feature_details'),
                    "weights": result.get('weights')
                }
                
            except Exception as e:
                print(f"⚠️ Ensemble verification failed: {e}, falling back to simple verification")
                # Fall through to simple verification
        
        # Fallback: Simple histogram-based verification
        return self._verify_writer_simple_fallback(submission_image_path, baseline_image_paths)
    
    def _verify_writer_simple_fallback(
        self,
        submission_image_path: Path,
        baseline_image_paths: List[Path]
    ) -> Dict:
        """
        Fallback simple writer verification using histogram correlation
        """
        try:
            # Load submission image
            submission_img = cv2.imread(str(submission_image_path), cv2.IMREAD_GRAYSCALE)
            if submission_img is None:
                raise ValueError("Failed to load submission image")
            
            # Resize for comparison
            submission_img = cv2.resize(submission_img, (224, 224))
            
            # Compare with each baseline
            similarities = []
            for baseline_path in baseline_image_paths:
                try:
                    baseline_img = cv2.imread(str(baseline_path), cv2.IMREAD_GRAYSCALE)
                    if baseline_img is None:
                        continue
                    
                    baseline_img = cv2.resize(baseline_img, (224, 224))
                    
                    # Histogram correlation
                    hist_submission = cv2.calcHist([submission_img], [0], None, [256], [0, 256])
                    hist_baseline = cv2.calcHist([baseline_img], [0], None, [256], [0, 256])
                    
                    hist_submission = cv2.normalize(hist_submission, hist_submission).flatten()
                    hist_baseline = cv2.normalize(hist_baseline, hist_baseline).flatten()
                    
                    correlation = cv2.compareHist(hist_submission, hist_baseline, cv2.HISTCMP_CORREL)
                    similarities.append(max(0, correlation))
                    
                except Exception as e:
                    print(f"Error comparing with baseline {baseline_path}: {e}")
                    continue
            
            if not similarities:
                return {
                    "verified": False,
                    "confidence": 0.0,
                    "similarity_score": 0.0,
                    "baseline_count": len(baseline_image_paths),
                    "flagged": True,
                    "decision": "ERROR",
                    "message": "Failed to compare with baseline samples",
                    "method": "histogram_fallback"
                }
            
            avg_similarity = float(np.mean(similarities)) * 100
            
            # Classification based on thresholds
            if avg_similarity > 85:
                verified = True
                flagged = False
                decision = "VERIFIED"
            elif avg_similarity > 50:
                verified = False
                flagged = True
                decision = "UNCERTAIN"
            else:
                verified = False
                flagged = True
                decision = "FLAGGED"
            
            return {
                "verified": verified,
                "confidence": min(avg_similarity, 100),
                "similarity_score": round(avg_similarity, 1),
                "baseline_count": len(similarities),
                "flagged": flagged,
                "decision": decision,
                "method": "histogram_fallback"
            }
            
        except Exception as e:
            return {
                "verified": False,
                "confidence": 0.0,
                "similarity_score": 0.0,
                "baseline_count": len(baseline_image_paths),
                "flagged": True,
                "decision": "ERROR",
                "error": str(e),
                "method": "histogram_fallback"
            }
    
    async def generate_forensic_report(
        self,
        ocr_result: Dict,
        plagiarism_result: Dict,
        writer_verification_result: Dict,
        quality_metrics: Dict
    ) -> Dict:
        """
        Generate comprehensive forensic analysis report
        
        Returns:
            Dict with complete analysis
        """
        # Determine overall status
        has_issues = []
        if plagiarism_result.get('flagged', False):
            has_issues.append('plagiarism')
        if writer_verification_result.get('flagged', False):
            has_issues.append('authenticity')
        if quality_metrics.get('quality_score', 100) < 60:
            has_issues.append('quality')
        
        overall_status = 'flagged' if has_issues else 'verified'
        
        return {
            "overall_status": overall_status,
            "flagged_categories": has_issues,
            "ocr_analysis": {
                "text_extracted": ocr_result.get('text', '')[:500],  # First 500 chars
                "confidence": ocr_result.get('confidence', 0.0),
                "word_count": ocr_result.get('word_count', 0),
                "char_count": ocr_result.get('char_count', 0),
                "status": "completed" if ocr_result.get('text') else "failed"
            },
            "plagiarism_analysis": {
                "score": plagiarism_result.get('similarity_score', 0.0),
                "flagged": plagiarism_result.get('flagged', False),
                "match_count": len(plagiarism_result.get('matches', [])),
                "top_matches": plagiarism_result.get('matches', [])[:3],
                "method": plagiarism_result.get('method', 'unknown')
            },
            "authenticity_analysis": {
                "verified": writer_verification_result.get('verified', False),
                "confidence": writer_verification_result.get('confidence', 'unknown'),
                "similarity_score": writer_verification_result.get('similarity_score', 0.0),
                "flagged": writer_verification_result.get('flagged', True)
            },
            "quality_metrics": quality_metrics,
            "recommendation": self._generate_recommendation(has_issues, plagiarism_result, writer_verification_result)
        }
    
    def _generate_recommendation(
        self,
        has_issues: List[str],
        plagiarism_result: Dict,
        writer_verification_result: Dict
    ) -> str:
        """Generate faculty recommendation based on analysis"""
        if not has_issues:
            return "✅ No issues detected. Submission appears authentic and original."
        
        recommendations = []
        if 'plagiarism' in has_issues:
            score = plagiarism_result.get('similarity_score', 0)
            if score > 85:
                recommendations.append(f"🔴 HIGH PLAGIARISM RISK ({score}%) - Immediate review required")
            elif score > 70:
                recommendations.append(f"🟡 MODERATE PLAGIARISM ({score}%) - Manual review recommended")
        
        if 'authenticity' in has_issues:
            conf = writer_verification_result.get('confidence', 'unknown')
            if conf == 'flagged':
                recommendations.append("🔴 WRITER MISMATCH - May not be student's handwriting")
            elif conf == 'review_needed':
                recommendations.append("🟡 UNCERTAIN AUTHENTICITY - Manual verification suggested")
        
        if 'quality' in has_issues:
            recommendations.append("⚠️ LOW IMAGE QUALITY - Results may be inaccurate")
        
        return " | ".join(recommendations) if recommendations else "⚠️ Issues detected - Manual review needed"
