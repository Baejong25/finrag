"""Streamlit UI for the financial-product RAG service. 실행: streamlit run app.py"""
import json
import logging
import os
from collections import defaultdict

import streamlit as st
from openai import OpenAIError

from finrag import config
from finrag.products import TYPE_NAMES, build_text, load_products as read_products, product_id
from finrag.rag.condition_search import search_by_conditions
from finrag.rag.graph import DISCLAIMER, build_graph
from finrag.rag.ingest import ensure_docs
from finrag.store.chroma import count, get_store

logger = logging.getLogger(__name__)

TYPE_LABELS = {
    **TYPE_NAMES,
}


@st.cache_data
def load_products() -> list[dict]:
    return read_products()


@st.cache_resource
def get_index_stores():
    return (
        get_store(config.META_COLLECTION),
        get_store(config.DOCS_COLLECTION),
    )


def product_label(item: dict) -> str:
    company = item.get("kor_co_nm", "금융회사 미상")
    name = item.get("fin_prdt_nm", "상품명 미상")
    return f"{company} · {name}"


def render_sources(cited: list[dict]) -> None:
    if not cited:
        return
    st.markdown("**답변 근거**")
    for evidence in cited:
        title = evidence.get("title") or "제목 미상"
        source = evidence.get("source") or "외부 문서"
        url = evidence.get("url", "")
        label = f"[근거 {evidence['n']}] {source} · {title}"
        if url.startswith(("https://", "http://")):
            st.markdown(f"- {label} ([원문]({url}))")
        else:
            st.markdown(f"- {label} · {url}")


def render_answer(answer: dict) -> None:
    st.markdown(answer.get("answer", ""))
    if answer.get("notice"):
        st.warning(answer["notice"])
    render_sources(answer.get("cited", []))


def run_rag(item: dict, question: str, label: str) -> dict:
    graph = build_graph()
    with st.status(label, expanded=True) as status:
        try:
            ensure_docs(
                item,
                question,
                on_progress=lambda message: status.update(label=message),
            )
            status.update(label="근거를 검색하고 답변을 생성하는 중...")
            result = graph.invoke({"item": item, "question": question})
        except (RuntimeError, OpenAIError, OSError, ValueError, KeyError):
            logger.exception("RAG request failed")
            status.update(label="처리에 실패했습니다.", state="error")
            raise
        status.update(label="답변이 준비되었습니다.", state="complete")
    return result


def main() -> None:
    st.set_page_config(
        page_title="FinRAG | 금융상품 근거 검색",
        page_icon="🏦",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(
        """
        <style>
        .block-container { max-width: 1320px; padding-top: 2rem; }
        [data-testid="stMetric"] {
            background: #f4f7fb; border: 1px solid #e6ebf2;
            padding: 0.8rem 1rem; border-radius: 0.8rem;
        }
        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 0.8rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.title("FinRAG")
    st.caption("금융상품 정보를 근거 문서와 함께 확인하는 도메인 지식 서비스")

    try:
        products = load_products()
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        st.error(str(exc))
        st.stop()

    products_by_id = {product_id(item): item for item in products}
    products_by_type: dict[str, list[dict]] = defaultdict(list)
    for item in products:
        products_by_type[item["product_type"]].append(item)
    available_types = [ptype for ptype in TYPE_LABELS if products_by_type[ptype]]

    with st.sidebar:
        st.header("금융상품 선택")
        product_type = st.selectbox(
            "상품 유형",
            available_types,
            format_func=lambda value: TYPE_LABELS.get(value, value),
            key="selected_product_type",
        )
        company_query = st.text_input("금융회사 필터", placeholder="회사명 일부 입력")
        type_products = products_by_type[product_type]
        if company_query.strip():
            type_products = [
                item for item in type_products
                if company_query.strip().casefold() in item.get("kor_co_nm", "").casefold()
            ]
        available_ids = [product_id(item) for item in type_products]
        if not available_ids:
            st.warning("조건에 맞는 금융회사가 없습니다. 필터를 지워 주세요.")
            st.stop()

        pending_id = st.session_state.pop("pending_product_id", None)
        if pending_id in available_ids:
            st.session_state["selected_product_id"] = pending_id
        elif st.session_state.get("selected_product_id") not in available_ids:
            st.session_state["selected_product_id"] = available_ids[0]
        selected_id = st.selectbox(
            "상담할 상품",
            available_ids,
            format_func=lambda pid: product_label(products_by_id[pid]),
            key="selected_product_id",
        )
        selected_item = products_by_id[selected_id]

        st.divider()
        st.subheader("색인 현황")
        meta_store, docs_store = get_index_stores()
        meta_count = count(meta_store)
        docs_count = count(docs_store)
        st.metric("상품 메타데이터", f"{meta_count:,} 청크")
        st.metric("외부 문서", f"{docs_count:,} 청크")
        if meta_count == 0:
            st.warning("상품 색인이 없습니다. `python scripts/index_meta.py`를 실행해 주세요.")
        if not os.getenv("OPENAI_API_KEY"):
            st.warning(".env에 OPENAI_API_KEY를 설정해야 검색과 답변을 사용할 수 있습니다.")
        if not config.CHAT_MODEL:
            st.warning(".env에 CHAT_MODEL을 설정해야 답변을 생성할 수 있습니다.")
        if not config.WIKI_CONTACT:
            st.warning(".env에 WIKI_CONTACT를 설정해야 위키백과 문서를 수집할 수 있습니다.")
        if st.button("현재 상품 대화 초기화", width="stretch"):
            st.session_state.setdefault("chat_histories", {}).pop(selected_id, None)
            st.rerun()

    st.subheader(product_label(selected_item))
    st.caption(
        f"{TYPE_LABELS.get(product_type, product_type)} · "
        f"데이터 기준일 {selected_item.get('collected_at', '미상')}"
    )
    if product_type in {"deposit", "saving"} and selected_item.get("options"):
        st.dataframe(
            [
                {
                    "기간(개월)": option.get("save_trm", ""),
                    "금리 유형": option.get("intr_rate_type_nm", ""),
                    "기본 금리(%)": option.get("intr_rate", ""),
                    "최고 금리(%)": option.get("intr_rate2", ""),
                }
                for option in selected_item["options"]
            ],
            hide_index=True,
            width="stretch",
        )
    with st.expander("상품 가입·이용 조건"):
        st.write(build_text(selected_item))

    chat_tab, discover_tab, compare_tab = st.tabs(
        ["상품 상담", "자연어 조건 탐색", "상품 조건 비교"]
    )

    with chat_tab:
        st.subheader("상품별 질의응답")
        st.caption("선택한 상품별로 대화가 따로 저장됩니다. 답변의 근거와 원문을 확인하세요.")
        histories = st.session_state.setdefault("chat_histories", {})
        history = histories.setdefault(selected_id, [])
        for turn in history:
            with st.chat_message(turn["role"]):
                if turn["role"] == "assistant" and turn.get("result"):
                    render_answer(turn["result"])
                else:
                    st.markdown(turn["content"])
        question = st.chat_input(
            "예: 가입 대상과 우대 금리 조건을 알려줘",
            key=f"chat_input_{selected_id}",
            disabled=not bool(os.getenv("OPENAI_API_KEY") and config.CHAT_MODEL)
            or meta_count == 0,
        )
        if question:
            history.append({"role": "user", "content": question})
            try:
                result = run_rag(selected_item, question, "관련 문서를 수집하고 답변을 준비합니다.")
                history.append({
                    "role": "assistant",
                    "content": result["answer"],
                    "result": result,
                })
            except (RuntimeError, OpenAIError, OSError, ValueError, KeyError):
                history.append({
                    "role": "assistant",
                    "content": "요청을 처리하지 못했습니다. API 설정과 실행 로그를 확인해 주세요.",
                })
                st.error("요청을 처리하지 못했습니다. API 설정과 실행 로그를 확인해 주세요.")
            st.rerun()
        st.info(DISCLAIMER)

    with discover_tab:
        st.subheader("자연어로 금융상품 찾기")
        st.caption("조건을 입력하면 의미 검색으로 후보를 찾고, 후보 메타데이터에서 확인되는 상품만 골라냅니다.")
        with st.form("condition_search_form"):
            condition = st.text_input(
                "원하는 조건",
                placeholder="예: 12개월 적금 중 최고 금리가 4% 이상인 상품",
            )
            submitted = st.form_submit_button(
                "조건에 맞는 상품 찾기",
                disabled=not bool(os.getenv("OPENAI_API_KEY") and config.CHAT_MODEL)
                or meta_count == 0,
                width="stretch",
            )
        if submitted:
            if not condition.strip():
                st.warning("검색할 조건을 입력해 주세요.")
            else:
                with st.status("상품 후보를 검색하고 조건을 확인합니다.", expanded=True) as status:
                    try:
                        matches = search_by_conditions(
                            condition.strip(), product_type, products, meta_store
                        )
                    except (RuntimeError, OpenAIError, OSError, ValueError, KeyError):
                        logger.exception("Condition search failed")
                        status.update(label="조건 검색에 실패했습니다.", state="error")
                        st.error("조건 검색에 실패했습니다. API 설정과 실행 로그를 확인해 주세요.")
                        matches = None
                    if matches is not None:
                        st.session_state["condition_results"] = {
                            "query": condition.strip(),
                            "product_type": product_type,
                            "ids": matches,
                        }
                        status.update(label="조건 검색이 완료되었습니다.", state="complete")

        condition_results = st.session_state.get("condition_results")
        if condition_results and condition_results["product_type"] == product_type:
            if condition_results["ids"]:
                st.write(f"조건: **{condition_results['query']}**")
                for pid in condition_results["ids"]:
                    item = products_by_id[pid]
                    with st.container(border=True):
                        st.markdown(f"**{product_label(item)}**")
                        st.caption(TYPE_LABELS.get(product_type, product_type))
                        st.write(build_text(item))
                        if st.button("이 상품 상담하기", key=f"discover_{pid}"):
                            st.session_state["pending_product_id"] = pid
                            st.rerun()
            else:
                st.info("현재 검색 후보 중 조건을 충족한다고 확인할 수 있는 상품이 없습니다.")

    with compare_tab:
        st.subheader("금융상품 조건 비교")
        st.caption("각 상품의 메타데이터와 연결 문서를 검색해, 상품별 근거를 나란히 확인합니다.")
        compare_ids = st.multiselect(
            "비교할 상품 (최대 4개)",
            available_ids,
            default=[selected_id],
            format_func=lambda pid: product_label(products_by_id[pid]),
            max_selections=4,
            key=f"compare_products_{product_type}",
        )
        comparison_question = st.text_input(
            "비교할 내용",
            value="가입 대상, 금리, 한도와 유의사항을 비교해줘.",
            key=f"comparison_question_{product_type}",
        )
        if st.button(
            "근거를 찾아 비교하기",
            disabled=len(compare_ids) < 2
            or not bool(os.getenv("OPENAI_API_KEY") and config.CHAT_MODEL)
            or meta_count == 0,
            width="stretch",
        ):
            if not comparison_question.strip():
                st.warning("비교할 내용을 입력해 주세요.")
            else:
                comparison_results = []
                for pid in compare_ids:
                    item = products_by_id[pid]
                    try:
                        result = run_rag(
                            item,
                            comparison_question.strip(),
                            f"{item.get('fin_prdt_nm', '상품')}의 근거를 찾습니다.",
                        )
                    except (RuntimeError, OpenAIError, OSError, ValueError, KeyError):
                        comparison_results.append((item, None))
                    else:
                        comparison_results.append((item, result))
                st.session_state["comparison_results"] = comparison_results
                st.session_state["comparison_type"] = product_type

        if st.session_state.get("comparison_type") == product_type:
            results = st.session_state.get("comparison_results", [])
            if results:
                st.markdown("### 상품별 비교 결과")
                for index, (item, result) in enumerate(results, start=1):
                    with st.container(border=True):
                        st.caption(f"상품 {index} · {TYPE_LABELS.get(product_type, product_type)}")
                        st.markdown(f"### {item.get('fin_prdt_nm', '상품')}")
                        st.caption(f"{item.get('kor_co_nm', '')} · 데이터 기준일 {item.get('collected_at', '미상')}")
                        st.markdown("**공식 상품 정보**")
                        st.write(build_text(item))
                        st.markdown("**질문에 대한 근거 기반 답변**")
                        if result:
                            render_answer(result)
                        else:
                            st.error("이 상품의 비교 결과를 만들지 못했습니다. 실행 로그를 확인해 주세요.")
        st.info(DISCLAIMER)


if __name__ == "__main__":
    main()
