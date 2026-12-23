from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import text

from app.identity import Credentials, Signup, authenticate, current, public
from app.predictions import HISTORY, Pick, entry, rankings, submit
from app.reads import match, view
from app.store import deliver

router = APIRouter(prefix="/api")


@router.post("/auth/signup", status_code=201)
def signup(request: Request, data: Signup):
    return authenticate(request, data, True)


@router.post("/auth/login")
def login(request: Request, data: Credentials):
    return authenticate(request, data, False)


@router.get("/auth/me")
def profile(user=Depends(current)):
    return {"user":public(user)}


@router.post("/matches/{id}/simulate")
def simulate(request: Request, id: str, user=Depends(current)):
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    if id != "demo":
        raise HTTPException(404, "Unknown match")
    with request.app.state.engine.begin() as c:
        return {"ball":deliver(c)}


@router.post("/matches/{id}/predictions", status_code=201)
def predict(request: Request, id: str, data: Pick, user=Depends(current),
            x_game_number: int | None = Header(None, ge=1)):
    with request.app.state.engine.begin() as c:
        return {"prediction":submit(c,id,user.id,data,x_game_number)}


@router.get("/matches/{id}/predictions/me")
def history(request: Request, id: str, user=Depends(current)):
    with view(request.app.state.engine) as c:
        match(c,id)
        rows = c.execute(text(HISTORY+" ORDER BY p.id DESC"),dict(mid=id,uid=user.id))
        return {"predictions":[entry(row) for row in rows]}


@router.get("/matches/{id}/leaderboard")
def leaderboard(request: Request, id: str, gameNumber: int | None = Query(None, ge=1)):
    with view(request.app.state.engine) as c:
        _, state = match(c,id)
        game = gameNumber or state["game"]
        if game > state["game"]:
            raise HTTPException(404, "Unknown game")
        return dict(gameNumber=game,leaderboard=rankings(c,id,game))
