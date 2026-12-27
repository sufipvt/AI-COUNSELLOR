
from langchain_text_splitters import RecursiveCharacterTextSplitter


def chunk_documents(pages):

    chunks = []

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        length_function=len
    )

    for page in pages:

        page_chunks = text_splitter.split_text(
            page["page_content"]
        )

        for chunk_index, chunk in enumerate(page_chunks):

            chunks.append({
                "id": f"chunk_{len(chunks)}",
                "page_content": chunk,
                "metadata": {
                    **page["metadata"],
                    "chunk_index": chunk_index
                }
            })

    return chunks
